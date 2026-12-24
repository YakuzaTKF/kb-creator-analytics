"""Measured memory of saved evidence. It never approves changes or claims causal gains."""
from copy import deepcopy
import hashlib
import re
from .domain import canonical, exact, identifier, require, utc


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def advance(previous, report, snapshots, evidence_digest, collection_id, now):
    require(isinstance(collection_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,96}", collection_id), "invalid_collection_id")
    require(previous.get("schema_version") == 1, "invalid_evolution_state")
    if previous.get("collection_id") == collection_id:
        return deepcopy(previous)
    available = {source["id"] for source in report.get("sources", []) if source["status"] in {"collected", "cached"}}
    collected = {snapshot["kind"] for key, snapshot in snapshots.items() if snapshot["rows"] and key in available}
    current = report["current"]
    fronts = {
        "creators": bool(current["observed_creators"]),
        "seo": "search_console" in collected,
        "acquisition": "ga4" in collected,
        "advertising": bool(current["financial_by_currency"]),
        "social": "youtube_public" in collected,
        "reliability": bool(current["latency_samples"] or current["event_counts"].get("session_error")),
    }
    new_evidence = evidence_digest != previous.get("evidence_digest")
    same_day = previous.get("observed_day") == now.date().isoformat()
    old_fronts = previous.get("fronts", {})
    observations, actions = {}, []
    for front, available in fronts.items():
        old = old_fronts.get(front, {})
        missing_days = 0 if available else min(365, old.get("missing_days", 0) + int(not same_day))
        observations[front] = {"coverage": "observed" if available else "missing_evidence", "missing_days": missing_days}
        if not available:
            actions.append({"id": "coverage-" + front, "front": front, "state": "needs_evidence",
                            "priority": min(5, 1 + missing_days // 3), "action": "connect_or_verify_source",
                            "benefit_verified": False, "integration_approved": False})
    for alert in report["alerts"]:
        if alert["severity"] == "investigate":
            actions.append({"id": "investigate-" + alert["code"], "front": "conversion", "state": "hypothesis",
                            "priority": 5, "action": "compare_coverage_and_recent_changes",
                            "evidence": {"path": "reports/latest.json", "section": "alerts",
                                         "input_revision": report["input_revision"]},
                            "benefit_verified": False, "integration_approved": False})
    history = deepcopy(previous.get("history", []))
    if new_evidence:
        history = (history + [{"collection_id": collection_id, "observed_at": now.isoformat(),
                               "evidence_digest": evidence_digest, "input_revision": report["input_revision"],
                               "observed_fronts": sum(fronts.values())}])[-90:]
    return {"schema_version": 1, "collection_id": collection_id, "observed_day": now.date().isoformat(),
            "observed_at": now.isoformat(), "evidence_digest": evidence_digest,
            "new_evidence": new_evidence, "fronts": observations, "history": history,
            "next_actions": sorted(actions, key=lambda row: (-row["priority"], row["id"])),
            "automatic_product_changes": False, "automatic_threshold_changes": False,
            "causal_benefit_verified": False}


def validate_feedback(value):
    exact(value, {"schema_version", "events"})
    require(value["schema_version"] == 1 and isinstance(value["events"], list) and len(value["events"]) <= 200,
            "invalid_feedback")
    seen = {}
    for item in value["events"]:
        exact(item, {"id", "front", "source_revision", "outcome", "evidence_url", "observed_at"})
        identifier(item["id"])
        require(item["front"] in {"creators", "seo", "acquisition", "advertising", "social", "reliability", "conversion"},
                "invalid_feedback_front")
        require(item["outcome"] in {"helpful", "not_useful", "regression", "inconclusive"}, "invalid_feedback_outcome")
        require(isinstance(item["source_revision"], str) and re.fullmatch(r"[a-f0-9]{40}", item["source_revision"]),
                "invalid_feedback_revision")
        require(isinstance(item["evidence_url"], str) and re.fullmatch(
            r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/(?:issues/[0-9]+|pull/[0-9]+|commit/[a-f0-9]{40}|actions/runs/[0-9]+)",
            item["evidence_url"]), "invalid_feedback_evidence")
        utc(item["observed_at"])
        require(item["id"] not in seen or seen[item["id"]] == item, "conflicting_feedback_id")
        seen[item["id"]] = item
    return list(seen.values())


def feedback_summary(events):
    return {"schema_version": 1, "events": events, "claims_independently_verified": False,
            "needs_recheck": sorted({row["front"] for row in events if row["outcome"] in {"regression", "not_useful"}}),
            "limit": "Linked reports are feedback, not independent verification or causal proof."}
