"""Railway wrapper for the clean baseline monitor.

Keeps only state synchronization and the run lock. Network fallbacks, relay
fetches, worker pools, throttling helpers and blocked-worker modes are gone.
"""
import hashlib
import json
import os
import uuid
from pathlib import Path

import requests

CONTROL_CENTER_URL = os.environ.get("CONTROL_CENTER_URL", "https://private-control-center-production.up.railway.app").rstrip("/")
SYNC_SECRET = os.environ.get("MONITOR_SYNC_SECRET", "").strip()
if not SYNC_SECRET:
    raise SystemExit("MONITOR_SYNC_SECRET is required")

NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
if not NTFY_TOPIC:
    NTFY_TOPIC = "pokemon30-" + hashlib.sha256(("pokemon-30th-ntfy:" + SYNC_SECRET).encode()).hexdigest()[:24]
os.environ["NTFY_TOPIC"] = NTFY_TOPIC
AUTH_HEADERS = {"Authorization": f"Bearer {SYNC_SECRET}"}


def acquire_run_lock(token):
    r = requests.post(f"{CONTROL_CENTER_URL}/api/monitor-lock/acquire", headers=AUTH_HEADERS,
                      json={"token": token, "mode": "baseline", "ttl": 3600}, timeout=(5, 15))
    if r.status_code == 409:
        print("Baseline übersprungen: anderer Lauf aktiv", flush=True)
        return False
    r.raise_for_status()
    return True


def release_run_lock(token):
    try:
        requests.post(f"{CONTROL_CENTER_URL}/api/monitor-lock/release", headers=AUTH_HEADERS,
                      json={"token": token}, timeout=(5, 15)).raise_for_status()
    except Exception as exc:
        print(f"Monitor-Lock konnte nicht freigegeben werden: {exc}", flush=True)


def load_remote_state():
    r = requests.get(f"{CONTROL_CENTER_URL}/api/monitor-state", headers=AUTH_HEADERS, timeout=(5, 20))
    r.raise_for_status()
    payload = r.json()
    if isinstance(payload.get("status"), dict):
        Path("status.json").write_text(json.dumps(payload["status"], ensure_ascii=False, indent=2), encoding="utf-8")


def publish_state():
    status = json.loads(Path("status.json").read_text(encoding="utf-8"))
    health = json.loads(Path("monitor_health.json").read_text(encoding="utf-8"))
    r = requests.post(f"{CONTROL_CENTER_URL}/api/update", headers=AUTH_HEADERS,
                      json={"status": status, "health": health}, timeout=(5, 30))
    r.raise_for_status()
    payload = r.json()
    print(f"Control Center aktualisiert: {payload.get('shops')} Shops, {payload.get('products')} Produkte", flush=True)


def main():
    token = uuid.uuid4().hex
    if not acquire_run_lock(token):
        return
    try:
        load_remote_state()
        import monitor
        monitor.main()
        publish_state()
    finally:
        release_run_lock(token)


if __name__ == "__main__":
    main()
