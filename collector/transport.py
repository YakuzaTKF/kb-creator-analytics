"""Bounded HTTPS JSON, exact host allowlists, no redirects and no body logging."""
import ipaddress
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from .domain import InvalidData, require

MAX_BYTES = 900_000


class SourceFailure(InvalidData):
    """Sanitized transport metadata, never a response body or credential."""
    def __init__(self, status, retry_after_seconds=0):
        super().__init__("source_http_failure")
        self.status = status
        self.retry_after_seconds = retry_after_seconds


def retry_after(value, now=None):
    if not value:
        return 0
    try:
        seconds = int(value) if value.isdigit() else int((parsedate_to_datetime(value) -
                      (now or datetime.now(timezone.utc))).total_seconds())
        return max(0, min(86_400, seconds))
    except (ValueError, TypeError, OverflowError):
        return 0


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(url, *, method="GET", body=None, headers=None, allowed_hosts=(), resolve=True, form=False):
    parsed = urllib.parse.urlsplit(url)
    require(parsed.scheme == "https" and parsed.hostname in allowed_hosts
            and not parsed.username and not parsed.password and parsed.port in (None, 443)
            and not parsed.fragment, "unapproved_endpoint")
    if resolve:
        try:
            addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
            require(addresses and all(ipaddress.ip_address(a[4][0]).is_global for a in addresses),
                    "nonpublic_endpoint")
        except OSError:
            raise InvalidData("network_unavailable") from None
    encoded = (urllib.parse.urlencode(body).encode() if form else json.dumps(body).encode()) if body is not None else None
    require(encoded is None or len(encoded) <= MAX_BYTES, "request_too_large")
    request = urllib.request.Request(url, data=encoded, method=method, headers={
        "Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded" if form else "application/json",
        "User-Agent": "kb-creator-analytics/1", **(headers or {}),
    })
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
            raw = response.read(MAX_BYTES + 1)
            require(len(raw) <= MAX_BYTES, "response_too_large")
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        raise SourceFailure(exc.code, retry_after(exc.headers.get("Retry-After"))) from None
    except (OSError, ValueError):
        raise InvalidData("network_or_json_failure") from None
