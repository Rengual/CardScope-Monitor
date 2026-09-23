"""Railway-specific monitor runner.

Keeps the generic monitor unchanged while smoothing outbound request bursts from
Railway. The monitor can still process shops/products concurrently, but starts
network fetches at a controlled global cadence to reduce retailer rate limits.
"""

import os
import threading
import time

import monitor
import monitor_engine as engine


_BASE_FETCH = engine.fetch
_FETCH_LOCK = threading.Lock()
_NEXT_FETCH_AT = 0.0
_INTERVAL = max(0.0, float(os.environ.get("REQUEST_INTERVAL_SECONDS", "0.20")))


def throttled_fetch(*args, **kwargs):
    global _NEXT_FETCH_AT
    if _INTERVAL > 0:
        with _FETCH_LOCK:
            now = time.monotonic()
            scheduled = max(now, _NEXT_FETCH_AT)
            _NEXT_FETCH_AT = scheduled + _INTERVAL
        delay = scheduled - now
        if delay > 0:
            time.sleep(delay)
    return _BASE_FETCH(*args, **kwargs)


engine.fetch = throttled_fetch
if hasattr(engine, "monitor"):
    engine.monitor.fetch = throttled_fetch

print(f"Railway Request-Throttle: {_INTERVAL:.2f}s zwischen Fetch-Starts", flush=True)
monitor.main()
