"""Source-scoped polling checkpoints, verified cached evidence and bounded retry windows."""
from copy import deepcopy
from datetime import timedelta
from .domain import canonical, exact, identifier, integer, require, utc
from .evolution import digest
from .sources import ADAPTERS
from .transport import request_json, SourceFailure

DEFAULT_INTERVALS = {"search_console": 360, "ga4": 180, "youtube_public": 120}
POLICY = "source-checkpoints-v1"


def collect_managed(configs, now, state, previous, http=request_json):
    require(isinstance(configs, list) and len(configs) <= 12, "invalid_sources")
    exact(state, {"schema_version", "sources"})
    require(state["schema_version"] == 1 and isinstance(state["sources"], dict)
            and len(state["sources"]) <= 12, "invalid_source_checkpoints")
    snapshots, statuses, checkpoints, seen = {}, [], {}, set()
    for config in configs:
        key, kind = identifier(config["id"]), config.get("kind")
        require(key not in seen and kind in ADAPTERS and type(config.get("enabled")) is bool, "invalid_source")
        seen.add(key)
        interval = integer(config.get("min_interval_minutes", DEFAULT_INTERVALS[kind]), 30, 1440)
        if not config["enabled"]:
            statuses.append({"id": key, "kind": kind, "status": "disabled"})
            continue
        config_digest = digest({"policy": POLICY, "config": config})
        old = state["sources"].get(key, {})
        old = old if old.get("config_digest") == config_digest else {}
        cached = previous.get(key) if old.get("snapshot_digest") else None
        if cached is not None:
            require(digest(cached) == old["snapshot_digest"], "source_snapshot_integrity_failed")
            require(cached.get("source_id") == key and cached.get("kind") == kind, "source_snapshot_identity_failed")
        if old:
            integer(old.get("failures"), 0, 1000)
            require(utc(old["last_attempt_at"]) <= now + timedelta(minutes=5), "future_source_checkpoint")
            require(utc(old["next_due_at"]) <= utc(old["last_attempt_at"]) + timedelta(hours=24),
                    "source_retry_window_invalid")
            if old.get("last_success_at"):
                require(utc(old["last_success_at"]) <= utc(old["last_attempt_at"]), "source_success_time_invalid")
        due = not old or now >= utc(old["next_due_at"]) or (not cached and old.get("failures", 0) == 0)
        if not due:
            checkpoints[key] = deepcopy(old)
            if cached is not None:
                snapshots[key] = deepcopy(cached)
            statuses.append({"id": key, "kind": kind, "status": "backoff" if old["failures"] else "cached",
                             "last_success_at": old.get("last_success_at"), "next_due_at": old["next_due_at"],
                             "coverage": cached.get("coverage") if cached else None,
                             "retained_previous_success": bool(cached)})
            continue
        try:
            result = ADAPTERS[kind](config, now, http)
            snapshot = {"schema_version": 1, "source_id": key, "collected_at": now.isoformat(), **result}
            require(len(canonical(snapshot).encode()) <= 600_000, "source_snapshot_too_large")
            snapshots[key] = snapshot
            checkpoints[key] = {"config_digest": config_digest, "last_attempt_at": now.isoformat(),
                                "last_success_at": now.isoformat(), "next_due_at": (now + timedelta(minutes=interval)).isoformat(),
                                "failures": 0, "snapshot_digest": digest(snapshot)}
            statuses.append({"id": key, "kind": kind, "status": "collected", "coverage": result["coverage"],
                             "last_success_at": now.isoformat(), "next_due_at": checkpoints[key]["next_due_at"]})
        except (ValueError, KeyError, TypeError) as error:
            failures = min(1000, old.get("failures", 0) + 1)
            wait = max(min(21_600, 300 * 2 ** min(failures - 1, 7)),
                       error.retry_after_seconds if isinstance(error, SourceFailure) else 0)
            checkpoints[key] = {"config_digest": config_digest, "last_attempt_at": now.isoformat(),
                                "last_success_at": old.get("last_success_at"),
                                "next_due_at": (now + timedelta(seconds=wait)).isoformat(),
                                "failures": failures, "snapshot_digest": old.get("snapshot_digest")}
            if cached is not None:
                snapshots[key] = deepcopy(cached)
            statuses.append({"id": key, "kind": kind, "status": "collection_failed", "retry_at": checkpoints[key]["next_due_at"],
                             "last_success_at": old.get("last_success_at"), "retained_previous_success": bool(cached),
                             "error_class": "rate_limited" if isinstance(error, SourceFailure) and error.status == 429
                             else "access_denied" if isinstance(error, SourceFailure) and error.status in (401, 403)
                             else "source_unavailable_or_invalid"})
    return snapshots, statuses, {"schema_version": 1, "sources": checkpoints}
