import os
import socket
import threading
import time
from pathlib import Path

import requests
import urllib3.util.connection as urllib3_connection
from flask import jsonify, request

from app import app, _machine_claims

# This service has outbound IPv6 disabled. Keep the relay on IPv4.
urllib3_connection.allowed_gai_family = lambda: socket.AF_INET

NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
NTFY_ATTEMPTS = 3
DATA_DIR = Path(os.environ.get("CONTROL_CENTER_DATA_DIR", "/tmp/pokemon-30th-control-center"))
TEST_MARKER = DATA_DIR / "ntfy_relay_test_v1.done"


def _send_ntfy(title, message, click_url=""):
    if not NTFY_TOPIC:
        raise RuntimeError("NTFY_TOPIC not configured")

    headers = {"Title": str(title)[:200], "Priority": "urgent"}
    if str(click_url).startswith("https://") or str(click_url).startswith("http://"):
        headers["Click"] = str(click_url)

    last_error = None
    for attempt in range(1, NTFY_ATTEMPTS + 1):
        try:
            response = requests.post(
                f"https://ntfy.sh/{NTFY_TOPIC}",
                data=str(message).encode("utf-8"),
                headers=headers,
                timeout=(5, 10),
            )
            response.raise_for_status()
            event_id = ""
            try:
                event_id = str(response.json().get("id") or "")
            except Exception:
                pass
            print(f"NTFY RELAY: success attempt={attempt} event_id={event_id or '-'}", flush=True)
            return {"ok": True, "attempt": attempt, "event_id": event_id}
        except Exception as exc:
            last_error = exc
            print(f"NTFY RELAY: attempt {attempt}/{NTFY_ATTEMPTS} failed | {exc}", flush=True)
            if attempt < NTFY_ATTEMPTS:
                time.sleep(2)

    raise last_error or RuntimeError("ntfy delivery failed")


@app.post("/api/notify")
def notify():
    try:
        _machine_claims()
    except PermissionError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 401
    except Exception as exc:
        return jsonify({"ok": False, "error": f"invalid machine token: {exc}"}), 403

    payload = request.get_json(silent=True) or {}
    title = str(payload.get("title") or "Pokemon 30th Monitor")
    message = str(payload.get("message") or "")
    click_url = str(payload.get("click_url") or "").strip()
    if not message:
        return jsonify({"ok": False, "error": "message missing"}), 400

    try:
        return jsonify(_send_ntfy(title, message, click_url))
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502


def _startup_delivery_test():
    if TEST_MARKER.exists():
        return
    try:
        result = _send_ntfy(
            "Pokemon 30th Monitor - TEST",
            "Test: Control Center erreicht dein ntfy Topic restocktcgmaster90.",
        )
        TEST_MARKER.parent.mkdir(parents=True, exist_ok=True)
        TEST_MARKER.write_text(str(result.get("event_id") or "ok"), encoding="utf-8")
        print(f"NTFY STARTUP TEST: success event_id={result.get('event_id') or '-'}", flush=True)
    except Exception as exc:
        print(f"NTFY STARTUP TEST: failed | {exc}", flush=True)


# Diagnostic is non-blocking and runs only until one delivery succeeds. The
# marker lives on the persistent control-center volume.
threading.Thread(target=_startup_delivery_test, name="ntfy-startup-test", daemon=True).start()
