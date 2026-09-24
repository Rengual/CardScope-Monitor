"""Railway wrapper for the clean baseline monitor.

Keeps only state synchronization and a short-lived renewable run lock. If a
Railway container is interrupted, the lock now expires within a few minutes
instead of blocking later cron/manual runs for a long time.
"""
import hashlib
import json
import os
import socket
import threading
import time
import uuid
from pathlib import Path

import requests
import urllib3.util.connection as urllib3_connection

# Railway outbound IPv6 is disabled for this service. Force requests onto IPv4
# so hosts with an IPv6 DNS record cannot intermittently fail with ENETUNREACH.
urllib3_connection.allowed_gai_family = lambda: socket.AF_INET

CONTROL_CENTER_URL = os.environ.get("CONTROL_CENTER_URL", "https://private-control-center-production.up.railway.app").rstrip("/")
SYNC_SECRET = os.environ.get("MONITOR_SYNC_SECRET", "").strip()
if not SYNC_SECRET:
    raise SystemExit("MONITOR_SYNC_SECRET is required")

NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
if not NTFY_TOPIC:
    NTFY_TOPIC = "pokemon30-" + hashlib.sha256(("pokemon-30th-ntfy:" + SYNC_SECRET).encode()).hexdigest()[:24]
os.environ["NTFY_TOPIC"] = NTFY_TOPIC
AUTH_HEADERS = {"Authorization": f"Bearer {SYNC_SECRET}"}

LOCK_TTL = 240
LOCK_HEARTBEAT_SECONDS = 60
NTFY_DIAG_ID = "2026-09-24-delivery-v2"


def _set_run_lock(token):
    return requests.post(
        f"{CONTROL_CENTER_URL}/api/monitor-lock/acquire",
        headers=AUTH_HEADERS,
        json={"token": token, "mode": "baseline", "ttl": LOCK_TTL},
        timeout=(5, 15),
    )


def acquire_run_lock(token):
    r = _set_run_lock(token)
    if r.status_code == 409:
        print("Baseline übersprungen: anderer Lauf aktiv", flush=True)
        return False
    r.raise_for_status()
    return True


def keep_run_lock_alive(token, stop_event):
    while not stop_event.wait(LOCK_HEARTBEAT_SECONDS):
        try:
            r = _set_run_lock(token)
            r.raise_for_status()
        except Exception as exc:
            print(f"Monitor-Lock Heartbeat fehlgeschlagen: {exc}", flush=True)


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


def run_ntfy_delivery_diagnostic_once():
    """Post one real test event and verify that ntfy itself stores it."""
    try:
        status = json.loads(Path("status.json").read_text(encoding="utf-8"))
    except Exception:
        status = {}
    if status.get("_ntfy_diag_id") == NTFY_DIAG_ID:
        return

    message = f"NTFY DELIVERY TEST {int(time.time())}"
    post = requests.post(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=message.encode("utf-8"),
        headers={"Title": "Pokemon 30th Monitor - DELIVERY TEST", "Priority": "urgent"},
        timeout=(5, 15),
    )
    post.raise_for_status()
    try:
        accepted = post.json()
    except Exception:
        accepted = {}
    event_id = str(accepted.get("id") or "")

    poll = requests.get(
        f"https://ntfy.sh/{NTFY_TOPIC}/json",
        params={"poll": "1", "since": "10m"},
        timeout=(5, 15),
    )
    poll.raise_for_status()
    found = False
    for line in poll.text.splitlines():
        try:
            event = json.loads(line)
        except Exception:
            continue
        if (event_id and str(event.get("id") or "") == event_id) or event.get("message") == message:
            found = True
            break

    topic_fingerprint = hashlib.sha256(NTFY_TOPIC.encode()).hexdigest()[:12]
    print(
        f"NTFY DIAG: post={post.status_code} event_id={event_id or '-'} "
        f"poll={poll.status_code} stored={found} topic_fp={topic_fingerprint}",
        flush=True,
    )
    if found:
        status["_ntfy_diag_id"] = NTFY_DIAG_ID
        Path("status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    token = uuid.uuid4().hex
    if not acquire_run_lock(token):
        return

    stop_event = threading.Event()
    heartbeat = threading.Thread(
        target=keep_run_lock_alive,
        args=(token, stop_event),
        name="monitor-lock-heartbeat",
        daemon=True,
    )
    heartbeat.start()

    try:
        load_remote_state()
        run_ntfy_delivery_diagnostic_once()
        import monitor
        monitor.main()
        publish_state()
    finally:
        stop_event.set()
        heartbeat.join(timeout=2)
        release_run_lock(token)


if __name__ == "__main__":
    main()
