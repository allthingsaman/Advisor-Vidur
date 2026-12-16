"""One small door to the internet.

Every web call in Vidur goes through request(). Tests swap the transport for a fake one, so no test
ever touches the network, and every error text is scrubbed of keys before anyone can see it.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from . import keys

# A plain reader name. Nothing about the owner or the project goes to outside services.
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) feed-reader"


class NetError(Exception):
    """The call could not be made, or the reply could not be used. The text is always safe to show."""


@dataclass
class Response:
    status: int
    body: bytes = b""
    headers: dict = field(default_factory=dict)

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")

    def json(self):
        try:
            return json.loads(self.body)
        except ValueError as e:
            raise NetError(f"the reply was not JSON (HTTP {self.status})") from e


def _urllib_transport(method, url, headers, body, timeout) -> Response:
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return Response(r.status, r.read(), {k.lower(): v for k, v in r.headers.items()})
    except urllib.error.HTTPError as e:
        return Response(e.code, e.read(), {k.lower(): v for k, v in e.headers.items()})


_transport = _urllib_transport


def set_transport(fn):
    """Swap the function that really makes the call. Returns the old one, to put it back."""
    global _transport
    old, _transport = _transport, fn
    return old


_meter = None          # fn(method, url, status, headers) after every call that got an answer (instagram.graph_meter counts Meta's)


def set_meter(fn):
    """Put a meter on every call; returns the one it replaces."""
    global _meter
    old, _meter = _meter, fn
    return old


_before: list = []     # fns run before every call (db.release: never hold a database write while the internet answers)


def add_before(fn) -> None:
    """Run fn() before every call (once per fn); a failing fn never stops the call."""
    if fn not in _before:
        _before.append(fn)


def request(method: str, url: str, headers: dict | None = None, body: bytes | None = None,
            timeout: float = 25) -> Response:
    """Make one call. An HTTP error status comes back as a Response; only a failed connection raises."""
    for fn in _before:
        try:
            fn()
        except Exception:
            pass
    h = {"User-Agent": USER_AGENT}
    h.update(headers or {})
    try:
        r = _transport(method, url, h, body, timeout)
    except NetError:
        raise
    except Exception as e:  # a timeout, no connection, a broken reply
        raise NetError(keys.scrub(f"{type(e).__name__}: {e}")) from None
    if _meter is not None:
        try:
            _meter(method, url, r.status, r.headers)
        except Exception:   # a meter never breaks a call
            pass
    return r


def get(url: str, headers: dict | None = None, timeout: float = 25) -> Response:
    return request("GET", url, headers, None, timeout)


def post_json(url: str, payload, headers: dict | None = None, timeout: float = 60) -> Response:
    h = {"Content-Type": "application/json", "Accept": "application/json"}
    h.update(headers or {})
    return request("POST", url, h, json.dumps(payload).encode("utf-8"), timeout)
