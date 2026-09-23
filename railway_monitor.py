import hashlib
import json
import os
import subprocess
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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

# GitHub Actions used to provide NTFY_TOPIC as a GitHub secret. Railway cannot
# read GitHub secret values, so derive a stable private topic from the existing
# machine secret when no explicit Railway NTFY_TOPIC is configured.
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

    # The blocked worker only checks a tiny retry subset. Its 2/2 health must
    # not overwrite the health of the complete main scan. Passing no explicit
    # health makes the Control Center derive overall health from the full state.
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


class TokenHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"value": SYNC_SECRET}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format, *_args):
        return


def start_local_token_bridge():
    server = ThreadingHTTPServer(("127.0.0.1", 0), TokenHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] = f"http://127.0.0.1:{port}/token"
    os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"] = "railway-monitor"
    return server


def main():
    print(f"Railway-Monitor startet: mode={MODE}", flush=True)
    if AUTO_NTFY_TOPIC:
        print(f"Railway-ntfy automatisch: {NTFY_TOPIC}", flush=True)

    lock_token = uuid.uuid4().hex
    if not acquire_run_lock(lock_token):
        return

    try:
        load_remote_state()
        server = start_local_token_bridge()
        env = os.environ.copy()
        env["MONITOR_MODE"] = MODE
        env["NTFY_TOPIC"] = NTFY_TOPIC
        env["RETAIL_RELAY_URL"] = f"{CONTROL_CENTER_URL}/api/retailer-fetch"
        try:
            result = subprocess.run([sys.executable, "-u", "railway_runner.py"], env=env)
        finally:
            server.shutdown()
            server.server_close()

        if Path("status.json").exists():
            publish_state()
        if result.returncode:
            raise SystemExit(result.returncode)
    finally:
        release_run_lock(lock_token)


if __name__ == "__main__":
    main()
