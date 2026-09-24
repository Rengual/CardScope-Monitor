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
NTFY_SELFTEST_ID = "2026-09-24-ntfy-path-v1"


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


def force_ntfy_ipv4(monitor_module):
    """Railway has IPv6 egress disabled; keep only ntfy traffic on IPv4."""
    original_send_ntfy = monitor_module.send_ntfy

    def send_ntfy_ipv4(*args, **kwargs):
        original_family = urllib3_connection.allowed_gai_family
        try:
            urllib3_connection.allowed_gai_family = lambda: socket.AF_INET
            return original_send_ntfy(*args, **kwargs)
        finally:
            urllib3_connection.allowed_gai_family = original_family

    monitor_module.send_ntfy = send_ntfy_ipv4


def run_ntfy_selftest_once(monitor_module):
    """Exercise the real ntfy send path once and persist a marker in monitor state."""
    try:
        status = json.loads(Path("status.json").read_text(encoding="utf-8"))
    except Exception:
        status = {}

    if status.get("_ntfy_selftest_id") == NTFY_SELFTEST_ID:
        return

    try:
        monitor_module.send_ntfy(
            "Pokemon 30th Monitor - TEST",
            "Testbenachrichtigung: Wenn du diese Nachricht siehst, funktioniert der ntfy-Weg von Railway.",
        )
    except Exception as exc:
        print(f"NTFY SELFTEST FEHLER | {exc}", flush=True)
        return

    status["_ntfy_selftest_id"] = NTFY_SELFTEST_ID
    Path("status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    print("NTFY SELFTEST: Benachrichtigung gesendet", flush=True)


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
        import monitor
        force_ntfy_ipv4(monitor)
        run_ntfy_selftest_once(monitor)
        monitor.main()
        publish_state()
    finally:
        stop_event.set()
        heartbeat.join(timeout=2)
        release_run_lock(token)


if __name__ == "__main__":
    main()
