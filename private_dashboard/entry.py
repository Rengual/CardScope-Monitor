import os
import socket
import time

import requests
import urllib3.util.connection as urllib3_connection
from flask import jsonify, request

from app import app, _machine_claims

# This service has outbound IPv6 disabled. Keep the relay on IPv4.
urllib3_connection.allowed_gai_family = lambda: socket.AF_INET

NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
NTFY_ATTEMPTS = 3


@app.post("/api/notify")
def notify():
    try:
        _machine_claims()
    except PermissionError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 401
    except Exception as exc:
        return jsonify({"ok": False, "error": f"invalid machine token: {exc}"}), 403

    if not NTFY_TOPIC:
        return jsonify({"ok": False, "error": "NTFY_TOPIC not configured"}), 503

    payload = request.get_json(silent=True) or {}
    title = str(payload.get("title") or "Pokemon 30th Monitor")[:200]
    message = str(payload.get("message") or "")
    click_url = str(payload.get("click_url") or "").strip()
    if not message:
        return jsonify({"ok": False, "error": "message missing"}), 400

    headers = {"Title": title, "Priority": "urgent"}
    if click_url.startswith("https://") or click_url.startswith("http://"):
        headers["Click"] = click_url

    last_error = None
    for attempt in range(1, NTFY_ATTEMPTS + 1):
        try:
            response = requests.post(
                f"https://ntfy.sh/{NTFY_TOPIC}",
                data=message.encode("utf-8"),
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
            return jsonify({"ok": True, "attempt": attempt, "event_id": event_id})
        except Exception as exc:
            last_error = exc
            print(f"NTFY RELAY: attempt {attempt}/{NTFY_ATTEMPTS} failed | {exc}", flush=True)
            if attempt < NTFY_ATTEMPTS:
                time.sleep(2)

    return jsonify({"ok": False, "error": str(last_error or "ntfy delivery failed")}), 502
