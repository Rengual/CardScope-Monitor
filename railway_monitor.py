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
NTFY_TEST_ID = "2026-09-24-restocktcgmaster90-v2"
NTFY_RETRY_ATTEMPTS = 4
NTFY_RETRY_DELAY_SECONDS = 2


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


def _read_status_file():
    try:
        payload = json.loads(Path("status.json").read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def _write_status_file(status):
    Path("status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")


def load_remote_state():
    r = requests.get(f"{CONTROL_CENTER_URL}/api/monitor-state", headers=AUTH_HEADERS, timeout=(5, 20))
    r.raise_for_status()
    payload = r.json()
    if isinstance(payload.get("status"), dict):
        _write_status_file(payload["status"])


def publish_state():
    status = _read_status_file()
    health = json.loads(Path("monitor_health.json").read_text(encoding="utf-8"))
    r = requests.post(f"{CONTROL_CENTER_URL}/api/update", headers=AUTH_HEADERS,
                      json={"status": status, "health": health}, timeout=(5, 30))
    r.raise_for_status()
    payload = r.json()
    print(f"Control Center aktualisiert: {payload.get('shops')} Shops, {payload.get('products')} Produkte", flush=True)


def _notification_key(item):
    raw = json.dumps(
        {
            "title": item.get("title", ""),
            "message": item.get("message", ""),
            "click_url": item.get("click_url", ""),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def install_reliable_ntfy(monitor_module):
    """Retry transient ntfy failures and persist real alerts that still fail."""
    original_send = monitor_module.send_ntfy
    status = _read_status_file()
    existing = status.get("_ntfy_pending", [])
    pending = [item for item in existing if isinstance(item, dict)] if isinstance(existing, list) else []

    def send_with_retry(title, message, click_url=None, queue_on_failure=True):
        last_error = None
        for attempt in range(1, NTFY_RETRY_ATTEMPTS + 1):
            try:
                result = original_send(title, message, click_url=click_url)
                if attempt > 1:
                    print(f"NTFY: Versand im Versuch {attempt} erfolgreich", flush=True)
                return result
            except Exception as exc:
                last_error = exc
                print(f"NTFY Versuch {attempt}/{NTFY_RETRY_ATTEMPTS} fehlgeschlagen | {exc}", flush=True)
                if attempt < NTFY_RETRY_ATTEMPTS:
                    time.sleep(NTFY_RETRY_DELAY_SECONDS)

        if queue_on_failure:
            pending.append({"title": title, "message": message, "click_url": click_url or ""})
        raise last_error or RuntimeError("ntfy delivery failed")

    # First retry any real notification that survived a previous run.
    previous = list(pending)
    pending.clear()
    for item in previous:
        try:
            send_with_retry(
                str(item.get("title") or "Pokemon 30th Monitor"),
                str(item.get("message") or ""),
                click_url=item.get("click_url") or None,
                queue_on_failure=False,
            )
            print("NTFY: ausstehende Benachrichtigung nachgeliefert", flush=True)
        except Exception:
            pending.append(item)

    def reliable_send(title, message, click_url=None):
        # Test messages are retried next cron via their marker, not added to the
        # persistent real-alert queue.
        is_test = "TEST" in str(title).upper()
        return send_with_retry(title, message, click_url=click_url, queue_on_failure=not is_test)

    monitor_module.send_ntfy = reliable_send
    return pending


def persist_ntfy_pending(pending):
    status = _read_status_file()
    unique = {}
    for item in pending:
        if isinstance(item, dict) and item.get("message"):
            unique[_notification_key(item)] = item
    if unique:
        status["_ntfy_pending"] = list(unique.values())
    else:
        status.pop("_ntfy_pending", None)
    _write_status_file(status)
    if unique:
        print(f"NTFY: {len(unique)} Benachrichtigung(en) für nächsten Lauf vorgemerkt", flush=True)


def run_ntfy_test_once(monitor_module):
    status = _read_status_file()
    if status.get("_ntfy_test_id") == NTFY_TEST_ID:
        return

    try:
        monitor_module.send_ntfy(
            "Pokemon 30th Monitor - TEST",
            "Test: Railway sendet jetzt an dein abonniertes Topic restocktcgmaster90.",
        )
    except Exception as exc:
        print(f"NTFY TEST noch nicht zugestellt | {exc}", flush=True)
        return

    status = _read_status_file()
    status["_ntfy_test_id"] = NTFY_TEST_ID
    _write_status_file(status)
    print("NTFY TEST: an restocktcgmaster90 gesendet", flush=True)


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
    pending = []

    try:
        load_remote_state()
        import monitor
        pending = install_reliable_ntfy(monitor)
        run_ntfy_test_once(monitor)
        monitor.main()
        persist_ntfy_pending(pending)
        publish_state()
    finally:
        # Never let an ntfy outage crash the monitor or lose a queued real alert.
        try:
            if pending:
                persist_ntfy_pending(pending)
        except Exception as exc:
            print(f"NTFY Queue konnte nicht gespeichert werden: {exc}", flush=True)
        stop_event.set()
        heartbeat.join(timeout=2)
        release_run_lock(token)


if __name__ == "__main__":
    main()
