"""Railway-specific monitor runner.

Keeps the generic monitor unchanged while smoothing outbound request bursts from
Railway. Failed retailer fetches get one final retry through the private
control-center service, which runs in another Railway region and therefore uses
a different outbound path.
"""

import os
import re
import threading
import time
from urllib.parse import urlsplit, urlunsplit

import requests

import monitor
import monitor_engine as engine


_BASE_FETCH = engine.fetch
_BASE_CANONICAL = monitor._canonical_product_url
_BASE_APPLY_MODE = engine._apply_mode
_FETCH_LOCK = threading.Lock()
_NEXT_FETCH_AT = 0.0
_INTERVAL = max(0.0, float(os.environ.get("REQUEST_INTERVAL_SECONDS", "0.30")))
_PRODUCT_WORKERS = max(1, int(os.environ.get("PRODUCT_WORKERS", "2")))
_CONTROL_CENTER_URL = os.environ.get(
    "CONTROL_CENTER_URL",
    "https://private-control-center-production.up.railway.app",
).rstrip("/")
_SYNC_SECRET = os.environ.get("MONITOR_SYNC_SECRET", "").strip()


def sanitize_url(url):
    clean = str(url or "").strip()
    # Some embedded Shopify JSON links are discovered with JSON punctuation
    # still attached, e.g. .../products/foo\",. Never request that suffix.
    clean = re.sub(r"[\"',]+$", "", clean)
    try:
        parts = urlsplit(clean)
        path = parts.path.replace("/collections//products/", "/products/")
        return urlunsplit((parts.scheme, parts.netloc, path, parts.query, parts.fragment))
    except Exception:
        return clean


def railway_relay_fetch(url):
    if not _SYNC_SECRET:
        raise RuntimeError("MONITOR_SYNC_SECRET fehlt für Railway-Relay")
    response = requests.post(
        f"{_CONTROL_CENTER_URL}/api/retailer-fetch",
        headers={"Authorization": f"Bearer {_SYNC_SECRET}"},
        json={"url": url},
        timeout=(5, 22),
    )
    response.raise_for_status()
    if not response.text.strip():
        raise RuntimeError("Railway-Relay lieferte leere Antwort")
    response.url = url
    response._railway_relay = True
    return response


def throttled_fetch(url, *args, **kwargs):
    global _NEXT_FETCH_AT
    clean_url = sanitize_url(url)
    if _INTERVAL > 0:
        with _FETCH_LOCK:
            now = time.monotonic()
            scheduled = max(now, _NEXT_FETCH_AT)
            _NEXT_FETCH_AT = scheduled + _INTERVAL
        delay = scheduled - now
        if delay > 0:
            time.sleep(delay)

    try:
        return _BASE_FETCH(clean_url, *args, **kwargs)
    except Exception as direct_error:
        try:
            response = railway_relay_fetch(clean_url)
            print(f"Railway-Zweitweg erfolgreich: {clean_url}", flush=True)
            return response
        except Exception as relay_error:
            raise RuntimeError(
                f"{direct_error}; Railway-Zweitweg fehlgeschlagen: {relay_error}"
            ) from direct_error


def canonical_product_url(url):
    return _BASE_CANONICAL(sanitize_url(url))


def railway_apply_mode(mode):
    # PokeIce was separated only because GitHub-hosted runners had trouble with
    # it. On Railway it has repeatedly checked cleanly. Use the existing full
    # selector for Railway's main job so one protected job covers all 149
    # active shops. Keep explicit blocked/full invocations unchanged.
    if str(mode or "").strip().lower() == "main":
        return _BASE_APPLY_MODE("full")
    return _BASE_APPLY_MODE(mode)


# Shopify/product detail checks can otherwise burst six requests per shop at
# once. Cap the Railway-only detail fan-out while preserving any stricter
# per-shop setting already present in the retailer catalog.
for _shop in engine.monitor.SHOPS:
    try:
        _configured = int(_shop.get("max_workers", _PRODUCT_WORKERS))
    except Exception:
        _configured = _PRODUCT_WORKERS
    _shop["max_workers"] = max(1, min(_configured, _PRODUCT_WORKERS))

engine.fetch = throttled_fetch
if hasattr(engine, "monitor"):
    engine.monitor.fetch = throttled_fetch
engine._canonical_product_url = canonical_product_url
engine._apply_mode = railway_apply_mode
monitor._canonical_product_url = canonical_product_url

print(
    f"Railway Request-Throttle: {_INTERVAL:.2f}s zwischen Fetch-Starts; "
    f"Produkt-Worker<={_PRODUCT_WORKERS}; Zweitweg=Control-Center",
    flush=True,
)
monitor.main()
