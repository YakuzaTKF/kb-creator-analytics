"""Bounded HTTPS JSON, exact host allowlists, no redirects and no body logging."""
import ipaddress
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from .domain import InvalidData, require

MAX_BYTES = 900_000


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
        if exc.code in (403, 429):
            raise InvalidData("source_denied_or_quota") from None
        raise InvalidData("http_failure") from None
    except (OSError, ValueError):
        raise InvalidData("network_or_json_failure") from None
