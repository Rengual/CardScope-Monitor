import hashlib
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import requests

CONTROL_CENTER_URL = os.environ.get(
    "CONTROL_CENTER_URL",
    "https://private-control-center-production.up.railway.app",
).rstrip("/")
SYNC_SECRET = os.environ.get("MONITOR_SYNC_SECRET", "").strip()
MODE = os.environ.get("MONITOR_MODE", "main").strip() or "main"

if not SYNC_SECRET:
    raise SystemExit("MONITOR_SYNC_SECRET is required")

# Railway cannot read the value of the former GitHub Actions secret. If no
# explicit Railway topic is configured, derive a stable private ntfy topic from
# the existing machine secret. The derived topic is printed once at startup so
# it can be subscribed to without exposing the machine secret itself.
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
AUTO_NTFY_TOPIC = False
if not NTFY_TOPIC:
    NTFY_TOPIC = "pokemon30-" + hashlib.sha256(
        ("pokemon-30th-ntfy:" + SYNC_SECRET).encode("utf-8")
    ).hexdigest()[:24]
    AUTO_NTFY_TOPIC = True

AUTH_HEADERS = {"Authorization": f"Bearer {SYNC_SECRET}"}


def acquire_run_lock(token):
    response = requests.post(
        f"{CONTROL_CENTER_URL}/api/monitor-lock/acquire",
        headers=AUTH_HEADERS,
        json={"token": token, "mode": MODE, "ttl": 900},
        timeout=(5, 15),
    )
    if response.status_code == 409:
        try:
            payload = response.json()
        except Exception:
            payload = {}
        print(
            f"Railway-Monitor übersprungen: anderer Lauf aktiv "
            f"(mode={payload.get('mode', 'unknown')})",
            flush=True,
        )
        return False
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(f"monitor lock acquire failed: {payload}")
    return True


def release_run_lock(token):
    try:
        response = requests.post(
            f"{CONTROL_CENTER_URL}/api/monitor-lock/release",
            headers=AUTH_HEADERS,
            json={"token": token},
            timeout=(5, 15),
        )
        response.raise_for_status()
    except Exception as exc:
        print(f"Monitor-Lock konnte nicht freigegeben werden: {exc}", flush=True)


def load_remote_state():
    response = requests.get(
        f"{CONTROL_CENTER_URL}/api/monitor-state",
        headers=AUTH_HEADERS,
        timeout=(5, 20),
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok") or not isinstance(payload.get("status"), dict):
        raise RuntimeError(f"invalid monitor-state payload: {payload}")
    Path("status.json").write_text(
        json.dumps(payload["status"], ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    if isinstance(payload.get("health"), dict):
        Path("monitor_health.json").write_text(
            json.dumps(payload["health"], ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )


def publish_state():
    status = json.loads(Path("status.json").read_text(encoding="utf-8"))
    health_path = Path("monitor_health.json")
    health = json.loads(health_path.read_text(encoding="utf-8")) if health_path.exists() else None

    # The blocked retry worker checks only a subset. Do not let its small
    # health report overwrite the health of the complete main scan.
    if MODE == "blocked":
        health = None

    response = requests.post(
        f"{CONTROL_CENTER_URL}/api/update",
        headers=AUTH_HEADERS,
        json={"status": status, "health": health},
        timeout=(5, 30),
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(f"control-center update failed: {payload}")
    print(
        f"Control Center aktualisiert: {payload.get('shops')} Shops, "
        f"{payload.get('products')} Produkte",
        flush=True,
    )


def main():
    print(f"Railway-Monitor startet: mode={MODE}", flush=True)
    if AUTO_NTFY_TOPIC:
        print(f"Railway-ntfy automatisch: {NTFY_TOPIC}", flush=True)

    lock_token = uuid.uuid4().hex
    if not acquire_run_lock(lock_token):
        return

    try:
        load_remote_state()
        env = os.environ.copy()
        env["MONITOR_MODE"] = MODE
        env["NTFY_TOPIC"] = NTFY_TOPIC
        result = subprocess.run([sys.executable, "-u", "railway_runner.py"], env=env)

        if Path("status.json").exists():
            publish_state()
        if result.returncode:
            raise SystemExit(result.returncode)
    finally:
        release_run_lock(lock_token)


if __name__ == "__main__":
    main()
