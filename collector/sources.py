"""Read-only official API adapters; no scraping, ads execution or secret propagation."""
from datetime import timedelta
from decimal import Decimal, InvalidOperation
import os
import re
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo
from .domain import exact, identifier, integer, require
from .transport import request_json


def secret(name):
    require(isinstance(name, str) and re.fullmatch(r"SOURCE_[A-Z0-9_]{1,60}", name), "invalid_secret_name")
    value = os.environ.get(name, "")
    require(bool(value), "source_credentials_missing")
    return value


def number(value):
    try:
        result = Decimal(str(value))
        require(result.is_finite() and 0 <= result <= 10**15, "invalid_source_metric")
        return int(result) if result == int(result) else float(result)
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("invalid_source_metric") from None


def google_token(config, http=request_json):
    # The producer supplies a short-lived access token through a secret. Never persist it.
    # Optional refresh flow stays entirely between this process and Google's OAuth endpoint.
    if "access_token_env" in config:
        return secret(config["access_token_env"])
    auth = config.get("oauth", {})
    exact(auth, {"client_id_env", "client_secret_env", "refresh_token_env"})
    response = http("https://oauth2.googleapis.com/token", method="POST", body={
        "client_id": secret(auth["client_id_env"]),
        "client_secret": secret(auth["client_secret_env"]),
        "refresh_token": secret(auth["refresh_token_env"]), "grant_type": "refresh_token",
    }, allowed_hosts=("oauth2.googleapis.com",), form=True)
    require(isinstance(response.get("access_token"), str), "oauth_failed")
    return response["access_token"]


def search_console(config, now, http=request_json):
    require(isinstance(config.get("site"), str) and len(config["site"]) <= 200, "invalid_site")
    end = now.astimezone(ZoneInfo("America/Los_Angeles")).date() - timedelta(days=3)
    start = end - timedelta(days=13)
    token = google_token(config, http)
    rows, capped = [], True
    for offset in range(0, 5000, 1000):
        result = http("https://www.googleapis.com/webmasters/v3/sites/" + quote(config["site"], safe="")
                      + "/searchAnalytics/query", method="POST", body={
                          "startDate": start.isoformat(), "endDate": end.isoformat(),
                          "dimensions": ["date", "device"], "type": "web", "dataState": "final",
                          "rowLimit": 1000, "startRow": offset,
                      }, headers={"Authorization": "Bearer " + token}, allowed_hosts=("www.googleapis.com",))
        page = result.get("rows", [])
        require(isinstance(page, list) and len(page) <= 1000, "invalid_source_rows")
        for row in page:
            require(len(row["keys"]) == 2, "invalid_source_dimensions")
            rows.append({"date": row["keys"][0], "device": row["keys"][1],
                         **{k: number(row[k]) for k in ("clicks", "impressions", "ctr", "position")}})
        if len(page) < 1000:
            capped = False
            break
    return {"kind": "search_console", "period": {"start": start.isoformat(), "end": end.isoformat()},
            "timezone": "America/Los_Angeles", "rows": rows,
            "coverage": "row_cap_reached" if capped else "provider_bounded",
            "limits": ["Search Console may omit rows; no search queries or visitor identities collected.",
                       "Search impressions are not advertising impressions.",
                       "Clicks are not equivalent to analytics sessions."]}


def ga4(config, now, http=request_json):
    require(re.fullmatch(r"[0-9]{1,20}", str(config.get("property_id", ""))), "invalid_property")
    end = now.date() - timedelta(days=2)
    start = end - timedelta(days=13)
    token = google_token(config, http)
    metrics = ["sessions", "engagedSessions", "screenPageViews", "keyEvents"]
    dimensions = ["date", "sessionDefaultChannelGroup"]
    rows, metadata, capped = [], {}, True
    for offset in range(0, 5000, 1000):
        result = http(f"https://analyticsdata.googleapis.com/v1beta/properties/{config['property_id']}:runReport",
                      method="POST", body={"dateRanges": [{"startDate": start.isoformat(), "endDate": end.isoformat()}],
                                           "dimensions": [{"name": k} for k in dimensions],
                                           "metrics": [{"name": k} for k in metrics], "limit": "1000", "offset": str(offset)},
                      headers={"Authorization": "Bearer " + token}, allowed_hosts=("analyticsdata.googleapis.com",))
        metadata = result.get("metadata", {})
        page = result.get("rows", [])
        require(isinstance(page, list) and len(page) <= 1000, "invalid_source_rows")
        for row in page:
            dims, values = row["dimensionValues"], row["metricValues"]
            require(len(dims) == 2 and len(values) == len(metrics), "invalid_source_dimensions")
            channel = dims[1]["value"]
            require(isinstance(channel, str) and len(channel) <= 100, "invalid_channel")
            rows.append({"date": dims[0]["value"], "channel": channel,
                         **{key: number(value["value"]) for key, value in zip(metrics, values)}})
        if offset + len(page) >= int(result.get("rowCount", 0)):
            capped = False
            break
    return {"kind": "ga4", "period": {"start": start.isoformat(), "end": end.isoformat()},
            "timezone": str(metadata.get("timeZone", "unknown"))[:100], "rows": rows,
            "coverage": "partial" if capped or metadata.get("subjectToThresholding")
            or metadata.get("dataLossFromOtherRow") or metadata.get("samplingMetadatas") else "reported",
            "limits": ["Key events follow the property's configuration; they are not confirmed ad revenue.",
                       "Property timezone is preserved; totals are not joined to Search Console per person."]}


def youtube(config, now, http=request_json):
    channels = config.get("channel_ids", [])
    require(isinstance(channels, list) and 1 <= len(channels) <= 50, "invalid_channels")
    require(all(isinstance(c, str) and re.fullmatch(r"UC[A-Za-z0-9_-]{22}", c) for c in channels), "invalid_channels")
    query = urlencode({"part": "statistics", "id": ",".join(channels), "key": secret(config["api_key_env"])})
    result = http("https://youtube.googleapis.com/youtube/v3/channels?" + query,
                  allowed_hosts=("youtube.googleapis.com",))
    rows = []
    for item in result.get("items", []):
        require(item["id"] in channels, "unexpected_channel")
        stats = item.get("statistics", {})
        rows.append({"channel_id": item["id"], "views_lifetime": number(stats.get("viewCount", 0)),
                     "videos": number(stats.get("videoCount", 0)),
                     "subscribers": None if stats.get("hiddenSubscriberCount") or "subscriberCount" not in stats
                     else number(stats["subscriberCount"])})
    return {"kind": "youtube_public", "observed_at": now.isoformat(), "rows": rows,
            "coverage": "reported" if len(rows) == len(set(channels)) else "partial",
            "limits": ["Public lifetime counters may be rounded, hidden or revised.",
                       "No conversion, site traffic or revenue attribution follows from these counters."]}


ADAPTERS = {"search_console": search_console, "ga4": ga4, "youtube_public": youtube}


def collect_sources(configs, now, http=request_json):
    require(isinstance(configs, list) and len(configs) <= 12, "invalid_sources")
    snapshots, status = {}, []
    seen = set()
    for config in configs:
        key = identifier(config["id"])
        require(key not in seen, "duplicate_source_id")
        seen.add(key)
        kind = config.get("kind")
        require(kind in ADAPTERS and type(config.get("enabled")) is bool, "invalid_source")
        if not config["enabled"]:
            status.append({"id": key, "kind": kind, "status": "disabled"})
            continue
        try:
            snapshot = ADAPTERS[kind](config, now, http)
            snapshots[key] = {"schema_version": 1, "source_id": key, "collected_at": now.isoformat(), **snapshot}
            status.append({"id": key, "kind": kind, "status": "collected", "coverage": snapshot["coverage"]})
        except (ValueError, KeyError, TypeError):
            # External error text, property IDs, tokens, queries and response bodies stay out of logs.
            status.append({"id": key, "kind": kind, "status": "collection_failed"})
    return snapshots, status
