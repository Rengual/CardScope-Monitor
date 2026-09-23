"""Railway-specific monitor runner.

Keeps the generic monitor unchanged while smoothing outbound request bursts from
Railway. The monitor can still process shops/products concurrently, but starts
network fetches at a controlled global cadence to reduce retailer rate limits.
"""

import os
import re
import threading
import time
from urllib.parse import urlsplit, urlunsplit

import monitor
import monitor_engine as engine


_BASE_FETCH = engine.fetch
_BASE_CANONICAL = monitor._canonical_product_url
_FETCH_LOCK = threading.Lock()
_NEXT_FETCH_AT = 0.0
_INTERVAL = max(0.0, float(os.environ.get("REQUEST_INTERVAL_SECONDS", "0.20")))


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


def throttled_fetch(url, *args, **kwargs):
    global _NEXT_FETCH_AT
    if _INTERVAL > 0:
        with _FETCH_LOCK:
            now = time.monotonic()
            scheduled = max(now, _NEXT_FETCH_AT)
            _NEXT_FETCH_AT = scheduled + _INTERVAL
        delay = scheduled - now
        if delay > 0:
            time.sleep(delay)
    return _BASE_FETCH(sanitize_url(url), *args, **kwargs)


def canonical_product_url(url):
    return _BASE_CANONICAL(sanitize_url(url))


engine.fetch = throttled_fetch
if hasattr(engine, "monitor"):
    engine.monitor.fetch = throttled_fetch
engine._canonical_product_url = canonical_product_url
monitor._canonical_product_url = canonical_product_url

print(f"Railway Request-Throttle: {_INTERVAL:.2f}s zwischen Fetch-Starts", flush=True)
monitor.main()
