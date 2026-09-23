"""Small startup safety net for the persistent Railway monitor lock.

A code deployment can terminate a monitor container before its finally block can
release the shared lock. The normal full scan is below five minutes, so a lock
older than six minutes at Control Center startup cannot belong to a healthy live
run and may be removed safely.
"""

import json
import os
import time
from pathlib import Path

DATA_DIR = Path(os.environ.get("CONTROL_CENTER_DATA_DIR", "/tmp/pokemon-30th-control-center"))
LOCK_FILE = DATA_DIR / "monitor_run_lock.json"
STALE_AFTER_SECONDS = 360

try:
    if LOCK_FILE.exists():
        payload = json.loads(LOCK_FILE.read_text(encoding="utf-8"))
        acquired_at = int(payload.get("acquired_at") or 0) if isinstance(payload, dict) else 0
        if acquired_at and int(time.time()) - acquired_at > STALE_AFTER_SECONDS:
            LOCK_FILE.unlink()
            print("STALE_MONITOR_LOCK_REMOVED", flush=True)
except Exception as exc:
    print(f"STALE_MONITOR_LOCK_CLEANUP_FAILED: {exc}", flush=True)
