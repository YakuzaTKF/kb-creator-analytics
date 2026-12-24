"""Validated, pseudonymous contracts and deterministic business metrics."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
import json
import re

VERSION = 1
EVENT_TYPES = frozenset({
    "signup_started", "signup_completed", "creator_activated", "visit", "page_view",
    "ad_opportunity", "ad_request", "sdk_ready", "ad_presented", "ad_completed",
    "access_confirmed", "session_error",
})
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}\Z")


class InvalidData(ValueError):
    """Only a fixed code may be shown in public logs; never the payload."""


def require(ok, code):
    if not ok:
        raise InvalidData(code)


def exact(obj, required, optional=()):
    require(isinstance(obj, dict), "object_required")
    require(set(required) <= obj.keys() <= set(required) | set(optional), "unexpected_fields")


def identifier(value):
    require(isinstance(value, str) and ID.fullmatch(value), "invalid_identifier")
    return value


def utc(value):
    require(isinstance(value, str) and len(value) <= 35, "invalid_timestamp")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        require(result.tzinfo is not None, "timezone_required")
        return result.astimezone(timezone.utc)
    except (ValueError, TypeError):
        raise InvalidData("invalid_timestamp") from None


def day(value):
    require(isinstance(value, str), "invalid_date")
    try:
        parsed = date.fromisoformat(value)
        require(parsed.isoformat() == value, "invalid_date")
        return parsed
    except ValueError:
        raise InvalidData("invalid_date") from None


def integer(value, low=0, high=10**12):
    require(type(value) is int and low <= value <= high, "invalid_integer")
    return value


def event(obj, now):
    required = {"event_id", "occurred_at", "event_type", "environment", "source", "session_id"}
    exact(obj, required, {"creator_id", "link_id", "content_id", "latency_ms"})
    for key in {"event_id", "session_id", "creator_id", "link_id", "content_id"} & obj.keys():
        identifier(obj[key])
    require(obj["event_type"] in EVENT_TYPES, "invalid_event_type")
    require(obj["environment"] in {"production", "test"}, "invalid_environment")
    require(obj["source"] in {"browser", "server"}, "invalid_event_source")
    occurred = utc(obj["occurred_at"])
    require(occurred <= now + timedelta(minutes=5), "future_event")
    if "latency_ms" in obj:
        integer(obj["latency_ms"], high=300_000)
    return {**obj, "occurred_at": occurred.isoformat()}


def settlement(obj, providers):
    required = {"settlement_id", "provider_id", "creator_id", "revision", "period_start",
                "period_end", "currency", "net_revenue_minor", "creator_share_minor",
                "operating_cost_minor", "valid_impressions", "status"}
    exact(obj, required)
    for key in ("settlement_id", "provider_id", "creator_id"):
        identifier(obj[key])
    require(obj["provider_id"] in providers, "untrusted_revenue_provider")
    require(obj["status"] == "confirmed", "unconfirmed_revenue")
    require(obj["currency"] in {"BRL", "USD", "EUR"}, "unsupported_currency")
    integer(obj["revision"], 1, 10**6)
    require(day(obj["period_start"]) <= day(obj["period_end"]), "invalid_period")
    for key in ("net_revenue_minor", "creator_share_minor"):
        integer(obj[key], -10**12)
    integer(obj["operating_cost_minor"])
    integer(obj["valid_impressions"])
    return dict(obj)


def merge_events(existing, incoming):
    result = {row["event_id"]: row for row in existing}
    for row in incoming:
        key = row["event_id"]
        require(key not in result or result[key] == row, "conflicting_event_id")
        result[key] = row
    return sorted(result.values(), key=lambda row: (row["occurred_at"], row["event_id"]))


def merge_settlements(existing, incoming):
    result = {(r["provider_id"], r["settlement_id"]): r for r in existing}
    for row in incoming:
        key = row["provider_id"], row["settlement_id"]
        old = result.get(key)
        if old:
            require(row["revision"] != old["revision"] or row == old, "conflicting_settlement_revision")
            require(row["creator_id"] == old["creator_id"] and row["currency"] == old["currency"],
                    "settlement_identity_changed")
        if not old or row["revision"] > old["revision"]:
            result[key] = row
    return sorted(result.values(), key=lambda r: (r["provider_id"], r["settlement_id"]))


def ratio(numerator, denominator):
    return round(numerator / denominator, 6) if denominator else None


def metrics(events, settlements, start, end):
    """UTC days, inclusive. Financial totals remain separated by currency."""
    rows = [r for r in events if r["environment"] == "production"
            and start <= utc(r["occurred_at"]).date() <= end]
    sessions = defaultdict(list)
    counts = Counter(r["event_type"] for r in rows)
    for row in rows:
        # First-party session IDs must be globally unique. Attribution is immutable per session.
        sessions[row["session_id"]].append(row)
    entered = reached = completed = single_page = 0
    for group in sessions.values():
        ordered = sorted(group, key=lambda r: (r["occurred_at"], r["event_id"]))
        attribution = {(r.get("creator_id"), r.get("link_id")) for r in ordered}
        require(len(attribution) == 1, "session_attribution_changed")
        visits = [r for r in ordered if r["event_type"] == "visit"]
        if not visits:
            continue
        entered += 1
        first = visits[0]["occurred_at"]
        pages = [r for r in ordered if r["event_type"] == "page_view" and r["occurred_at"] >= first]
        if pages:
            reached += 1
            single_page += len(pages) == 1
            completed += any(r["event_type"] == "access_confirmed" and r["source"] == "server"
                             and r["occurred_at"] >= pages[0]["occurred_at"] for r in ordered)
    financial = defaultdict(lambda: {"net_revenue_minor": 0, "creator_share_minor": 0,
                                    "operating_cost_minor": 0, "valid_impressions": 0})
    excluded = 0
    for row in settlements:
        left, right = day(row["period_start"]), day(row["period_end"])
        if start <= left and right <= end:
            for key in financial[row["currency"]]:
                financial[row["currency"]][key] += row[key]
        elif left <= end and right >= start:
            excluded += 1  # Never prorate an accounting statement without its source breakdown.
    for totals in financial.values():
        totals["margin_minor"] = (totals["net_revenue_minor"] - totals["creator_share_minor"]
                                  - totals["operating_cost_minor"])
        # Avoid misleading RPM when revenue statements do not cover all traffic in the window.
        totals["revenue_per_1000_visits_minor"] = None
    latencies = sorted(r["latency_ms"] for r in rows if "latency_ms" in r)
    return {
        "period": {"start": start.isoformat(), "end": end.isoformat(), "timezone": "UTC"},
        "event_counts": dict(sorted(counts.items())),
        "observed_creators": len({r["creator_id"] for r in rows if r.get("creator_id")}),
        "active_creators": len({r["creator_id"] for r in rows
                                if r.get("creator_id") and r["event_type"] == "visit"}),
        "funnel": {"visit_sessions": entered, "content_sessions": reached,
                   "access_sessions": completed, "content_rate": ratio(reached, entered),
                   "access_rate": ratio(completed, entered),
                   "single_page_rate": ratio(single_page, reached)},
        "session_error_rate": ratio(len({r["session_id"] for r in rows
                                         if r["event_type"] == "session_error"}), len(sessions)),
        "latency_p95_ms": latencies[max(0, (95 * len(latencies) + 99) // 100 - 1)] if latencies else None,
        "latency_samples": len(latencies), "financial_by_currency": dict(financial),
        "overlapping_statements_excluded": excluded,
        "sample_status": "sufficient" if entered >= 100 else "insufficient" if rows else "no_data",
    }


def build_report(events, settlements, now, connected=False):
    # Only complete UTC days are compared. Today's data is retained but excluded from trends.
    end = now.date() - timedelta(days=1)
    current = metrics(events, settlements, end - timedelta(days=6), end)
    previous = metrics(events, settlements, end - timedelta(days=13), end - timedelta(days=7))
    alerts = []
    if not connected:
        alerts.append({"code": "sources_not_connected", "severity": "configuration"})
    production = [r for r in events if r["environment"] == "production"]
    if connected and (not production or max(utc(r["occurred_at"]) for r in production) < now - timedelta(hours=48)):
        alerts.append({"code": "events_missing_or_stale", "severity": "data_quality"})
    if current["sample_status"] == previous["sample_status"] == "sufficient":
        before, after = previous["funnel"]["access_rate"], current["funnel"]["access_rate"]
        if before and after is not None and after < before * 0.8:
            alerts.append({"code": "access_rate_drop", "severity": "investigate",
                           "relative_change": round(after / before - 1, 6),
                           "causality": "not_established"})
    first_visits, visits_by_creator = {}, defaultdict(set)
    for row in production:
        if row.get("creator_id") and row["event_type"] == "visit":
            key, observed = row["creator_id"], utc(row["occurred_at"]).date()
            first_visits[key] = min(first_visits.get(key, observed), observed)
            visits_by_creator[key].add(observed)
    eligible = [key for key, first in first_visits.items() if first + timedelta(days=7) <= end]
    retained = sum(first_visits[key] + timedelta(days=7) in visits_by_creator[key] for key in eligible)
    return {"schema_version": VERSION, "generated_at": now.isoformat(),
            "status": "awaiting_sources" if not connected else current["sample_status"],
            "current": current, "previous": previous, "alerts": alerts,
            "observed_day7_retention": {"eligible_creators": len(eligible), "returned_on_day7": retained,
                                        "rate": ratio(retained, len(eligible)),
                                        "basis": "first_visit_in_retained_history_not_lifetime_signup"},
            "limits": ["Client events do not prove paid impressions or revenue.",
                       "No extrapolation, causal claim, automatic payout or product changes.",
                       "Missing collection is unknown, not zero business activity.",
                       "Financial totals include only fully contained confirmed statements."]}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
