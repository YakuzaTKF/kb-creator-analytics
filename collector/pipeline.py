"""A bounded pilot pipeline: immutable input, validation, private atomic promotion."""
from datetime import datetime, timedelta, timezone
import hashlib
import os
from .domain import (build_report, canonical, day, event, exact, identifier, merge_events,
                     merge_settlements, require, settlement, utc)
from .github_store import safe_path
from .evolution import advance, digest, validate_feedback, feedback_summary
from .retrieval import cards, seal_card
from .checkpoints import collect_managed
from .sources import collect_sources, secret
from .transport import request_json


def validate_config(config):
    exact(config, {"schema_version", "event_collection_enabled", "trusted_revenue_providers", "sources", "exporters"})
    require(config["schema_version"] == 1 and type(config["event_collection_enabled"]) is bool, "invalid_config")
    providers = config["trusted_revenue_providers"]
    require(isinstance(providers, list) and len(providers) <= 12 and len(set(providers)) == len(providers), "invalid_providers")
    for provider in providers:
        identifier(provider)
    require(isinstance(config["exporters"], list) and len(config["exporters"]) <= 4, "invalid_exporters")
    return config


def business_exports(configs, http=request_json):
    output, statuses = [], []
    for config in configs:
        exact(config, {"id", "enabled", "url", "allowed_host", "token_env"})
        identifier(config["id"])
        require(type(config["enabled"]) is bool, "invalid_exporter")
        if not config["enabled"]:
            statuses.append({"id": config["id"], "kind": "business_export", "status": "disabled"})
            continue
        try:
            payload = http(config["url"], headers={"Authorization": "Bearer " + secret(config["token_env"])},
                           allowed_hosts=(config["allowed_host"],))
            output.append(payload)
            statuses.append({"id": config["id"], "kind": "business_export", "status": "collected"})
        except ValueError:
            statuses.append({"id": config["id"], "kind": "business_export", "status": "collection_failed"})
    return output, statuses


def validate_batch(batch, providers, now):
    exact(batch, {"schema_version", "events", "settlements"})
    require(batch["schema_version"] == 1, "invalid_schema_version")
    require(isinstance(batch["events"], list) and len(batch["events"]) <= 2000, "batch_too_large")
    require(isinstance(batch["settlements"], list) and len(batch["settlements"]) <= 1000, "batch_too_large")
    return ([event(row, now) for row in batch["events"]],
            [settlement(row, providers) for row in batch["settlements"]])


def run(store, now=None, code_revision="unknown", http=request_json, collection_id=None):
    now = now or datetime.now(timezone.utc)
    config = validate_config(store.read("config/sources.json"))
    manifest = store.read("state/manifest.json")
    exact(manifest, {"schema_version", "event_files", "settlement_file"}, {"generated_at", "last_input_revision"})
    require(manifest["schema_version"] == 1 and isinstance(manifest["event_files"], list)
            and len(manifest["event_files"]) <= 31, "invalid_manifest")
    require(len(set(manifest["event_files"])) == len(manifest["event_files"]), "duplicate_partition")
    require(manifest["settlement_file"] == "state/settlements.json", "invalid_manifest")
    events = []
    for path in manifest["event_files"]:
        require(safe_path(path) and path.startswith("events/"), "invalid_event_partition")
        batch_events, _ = validate_batch({"schema_version": 1, "events": store.read(path), "settlements": []},
                                          config["trusted_revenue_providers"], now)
        events = merge_events(events, batch_events)
    existing_settlements = store.read(manifest["settlement_file"])
    require(isinstance(existing_settlements, list) and len(existing_settlements) <= 1000, "settlement_limit")
    settlements = [settlement(row, config["trusted_revenue_providers"]) for row in existing_settlements]
    integrity = store.read("state/integrity.json")
    require(integrity.get("algorithm") == "sha256" and integrity.get("ledger_digest") ==
            hashlib.sha256(canonical({"events": events, "settlements": settlements}).encode()).hexdigest(),
            "ledger_integrity_failed")
    inbox = store.read("inbox/batches.json")
    exact(inbox, {"schema_version", "files"})
    require(inbox["schema_version"] == 1 and isinstance(inbox["files"], list) and len(inbox["files"]) <= 20,
            "invalid_inbox")
    batches = []
    for path in inbox["files"]:
        require(safe_path(path) and path.startswith("inbox/"), "invalid_inbox_path")
        batches.append(store.read(path))
    exports, export_status = business_exports(config["exporters"], http)
    for payload in batches + exports:
        incoming_events, incoming_settlements = validate_batch(payload, config["trusted_revenue_providers"], now)
        events = merge_events(events, incoming_events)
        settlements = merge_settlements(settlements, incoming_settlements)
    cutoff = now.date() - timedelta(days=30)
    events = [row for row in events if utc(row["occurred_at"]).date() >= cutoff]
    require(len(events) <= 30_000 and len(settlements) <= 1000, "pilot_capacity_exceeded")
    # Validate identity over the entire retained ledger, even if a session crosses a report boundary.
    attribution = {}
    for row in events:
        key = row["environment"], row["session_id"]
        value = row.get("creator_id"), row.get("link_id")
        require(key not in attribution or attribution[key] == value, "session_attribution_changed")
        attribution[key] = value
    optional = getattr(store, "read_optional", lambda path, default: default)
    checkpoint_state = optional("state/source-checkpoints.json", {"schema_version": 1, "sources": {}})
    prior_snapshots = {source["id"]: optional("external/" + identifier(source["id"]) + ".json", None)
                       for source in config["sources"] if source.get("enabled")}
    snapshots, source_status, checkpoint_state = collect_managed(config["sources"], now, checkpoint_state,
                                                                 prior_snapshots, http)
    statuses = export_status + source_status
    failed = any(s["status"] in {"collection_failed", "backoff"} for s in statuses)
    report = build_report(events, settlements, now, connected=config["event_collection_enabled"])
    report.update({"sources": statuses, "input_revision": store.head, "code_revision": code_revision})
    report["collection_status"] = "partial" if failed else "complete" if any(s["status"] in {"collected", "cached"} for s in statuses) else "no_external_sources"
    if failed:
        report["alerts"].append({"code": "source_collection_failed", "severity": "data_quality"})
    previous_evolution = store.read("state/evolution.json")
    feedback = validate_feedback(store.read("feedback/inputs.json"))
    # Exclude polling timestamps: observing identical source data is not new learning.
    evidence_digest = digest({"events": events, "settlements": settlements,
                              "external": {key: {k: v for k, v in snapshot.items() if k not in {"collected_at", "observed_at"}}
                                           for key, snapshot in snapshots.items()}})
    evolution = advance(previous_evolution, report, snapshots, evidence_digest,
                        collection_id or "local-" + now.strftime("%Y%m%d%H%M%S"), now)
    # Cohort details and attribution stay exclusively in this private report.
    creator_ids = sorted({r["creator_id"] for r in events if r.get("creator_id")})
    require(len(creator_ids) <= 500, "creator_limit")
    from .domain import metrics
    end = now.date() - timedelta(days=1)
    by_creator = {key: metrics([r for r in events if r.get("creator_id") == key],
                              [r for r in settlements if r["creator_id"] == key], end - timedelta(days=6), end)
                  for key in creator_ids}
    files = {"reports/latest.json": report, "reports/creators.json": by_creator,
             "state/settlements.json": settlements,
             "state/evolution.json": evolution,
             "state/source-checkpoints.json": checkpoint_state,
             "reports/next-actions.json": {"schema_version": 1, "generated_at": now.isoformat(),
                                           "actions": evolution["next_actions"], "automatic_execution": False},
             "reports/feedback.json": feedback_summary(feedback),
             "state/heartbeat.json": {"attempted_at": now.isoformat(), "status": report["collection_status"],
                                      "business_status": report["status"], "sources": statuses,
                                      "input_revision": store.head, "code_revision": code_revision},
             "knowledge/contexts.json": cards(report)}
    # Each partition is bounded; overflow fails without modifying the vault.
    partitions = {}
    for row in events:
        path = "events/" + utc(row["occurred_at"]).date().isoformat() + ".json"
        partitions.setdefault(path, []).append(row)
    for partition in partitions.values():
        require(len(partition) <= 2000, "daily_partition_limit")
    files.update(partitions)
    files.update({"external/" + key + ".json": snapshot for key, snapshot in snapshots.items()})
    documents = files["knowledge/contexts.json"]
    documents.append({"id": "evolution", "title": "Evolução melhorias prioridades hipóteses ações feedback lacunas",
                      "generated_at": now.isoformat(), "status": "proposals_only",
                      "source": {"path": "reports/next-actions.json", "pointers": ["/actions"],
                                 "related": [{"path": "reports/feedback.json", "pointers": ["/needs_recheck"]},
                                             {"path": "state/evolution.json", "pointers": ["/causal_benefit_verified"]}]},
                      "evidence": {"actions": evolution["next_actions"], "needs_recheck": feedback_summary(feedback)["needs_recheck"],
                                   "causal_benefit_verified": False}})
    for key, snapshot in snapshots.items():
        source_state = next(row["status"] for row in source_status if row["id"] == key)
        documents.append({"id": "source-" + key, "title": {"search_console": "Google SEO busca orgânica cliques impressões CTR posição",
                           "ga4": "Aquisição tráfego canais Google redes sociais sessões conversões engajamento",
                           "youtube_public": "YouTube redes sociais audiência inscritos views sinais públicos"}[snapshot["kind"]],
                          "generated_at": snapshot["collected_at"],
                          "status": "stale_after_failure" if source_state in {"collection_failed", "backoff"} else snapshot["coverage"],
                          "source": {"path": "external/" + key + ".json", "pointers": ["/rows", "/coverage", "/limits"]},
                          "evidence": {"rows": snapshot["rows"][:20], "coverage": snapshot["coverage"],
                                       "limits": snapshot["limits"], "period": snapshot.get("period"),
                                       "timezone": snapshot.get("timezone"), "context_rows_truncated": len(snapshot["rows"]) > 20}})
    files["knowledge/contexts.json"] = [seal_card(doc) for doc in documents]
    files["state/manifest.json"] = {"schema_version": 1, "event_files": sorted(partitions),
                                     "settlement_file": "state/settlements.json", "generated_at": now.isoformat(),
                                     "last_input_revision": store.head}
    ledger_digest = hashlib.sha256(canonical({"events": events, "settlements": settlements}).encode()).hexdigest()
    files["state/integrity.json"] = {"algorithm": "sha256", "ledger_digest": ledger_digest,
                                    "scope": "active_ledger_only", "generated_at": now.isoformat()}
    store.write(files)
    return {"status": "partial" if failed else "saved", "business_status": report["status"]}
