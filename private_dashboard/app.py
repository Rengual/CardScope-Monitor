import hashlib
import hmac
import json
import os
import threading
import time
from datetime import timedelta
from functools import wraps
from pathlib import Path

import jwt
from flask import Flask, Response, jsonify, redirect, request, send_file, session
from jwt import PyJWKClient

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("CONTROL_CENTER_DATA_DIR", "/tmp/pokemon-30th-control-center"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
STATUS_FILE = DATA_DIR / "status.json"
HEALTH_FILE = DATA_DIR / "monitor_health.json"
UI_FILE = DATA_DIR / "index.html"
MONITOR_LOCK_FILE = DATA_DIR / "monitor_run_lock.json"
MONITOR_LOCK_GUARD = threading.Lock()

OIDC_ISSUER = "https://token.actions.githubusercontent.com"
OIDC_AUDIENCE = "pokemon-30th-control-center"
ALLOWED_REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "Rengual/Cardsrfun-monitor")
JWKS = PyJWKClient("https://token.actions.githubusercontent.com/.well-known/jwks")

AUTH_SECRET = os.environ.get("CC_PASSWORD", "")
if not AUTH_SECRET:
    raise RuntimeError("CC_PASSWORD must be configured")
MONITOR_SYNC_SECRET = os.environ.get("MONITOR_SYNC_SECRET", "").strip()

MAGIC_TOKEN = hashlib.sha256(("pokemon-30th-magic:" + AUTH_SECRET).encode("utf-8")).hexdigest()
SESSION_SECRET = hashlib.sha256(("pokemon-30th-session:" + AUTH_SECRET).encode("utf-8")).hexdigest()

app = Flask(__name__)
app.secret_key = SESSION_SECRET
app.permanent_session_lifetime = timedelta(days=180)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_SAMESITE="Strict",
)

print(f"CONTROL_CENTER_MAGIC_PATH=/magic/{MAGIC_TOKEN}", flush=True)


def _load_json(primary: Path, fallback: Path, default):
    for path in (primary, fallback):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return default


def _status():
    return _load_json(
        STATUS_FILE,
        APP_DIR / "status.json",
        {"products": {}, "shops": {}, "catalog": {}},
    )


def _derive_health(status):
    shops = status.get("shops", {}) if isinstance(status, dict) else {}
    failed = []
    blocked = []
    ok = 0
    latest = 0
    for shop_id, item in shops.items():
        item = item if isinstance(item, dict) else {}
        latest = max(latest, int(item.get("last_success") or 0), int(item.get("last_failure") or 0))
        if item.get("ok") is True:
            ok += 1
        elif item.get("external_blocked") is True:
            blocked.append({
                "id": shop_id,
                "name": item.get("name", shop_id),
                "reason": item.get("block_reason", "BLOCKED_BY_RETAILER"),
                "http_status": item.get("block_http_status"),
                "error": item.get("last_error", "extern blockiert"),
            })
        else:
            failed.append({
                "id": shop_id,
                "name": item.get("name", shop_id),
                "error": item.get("last_error", "kein erfolgreicher Status"),
            })
    total = len(shops)
    ratio = ok / total if total else 1.0
    if not total:
        health = "FAILED"
    elif blocked or failed:
        health = "DEGRADED" if ratio >= 0.5 else "FAILED"
    else:
        health = "OK"
    return {
        "health": health,
        "mode": "private-control-center",
        "total_shops": total,
        "successful_shops": ok,
        "blocked_shops": len(blocked),
        "failed_shops": len(failed),
        "tracked_shops": total,
        "success_ratio": round(ratio, 4),
        "products": len(status.get("products", {})) if isinstance(status, dict) else 0,
        "catalog_products": len(status.get("catalog", {})) if isinstance(status, dict) else 0,
        "blocked": blocked,
        "failed": failed,
        "latest_shop_timestamp": latest,
    }


def _health():
    saved = _load_json(HEALTH_FILE, APP_DIR / "monitor_health.json", None)
    return saved if isinstance(saved, dict) else _derive_health(_status())


def _valid_basic_auth():
    expected_user = os.environ.get("CC_USER", "")
    expected_password = os.environ.get("CC_PASSWORD", "")
    auth = request.authorization
    return bool(
        expected_user
        and expected_password
        and auth
        and hmac.compare_digest(auth.username or "", expected_user)
        and hmac.compare_digest(auth.password or "", expected_password)
    )


def _session_authenticated():
    return session.get("control_center_auth") is True


def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not (_session_authenticated() or _valid_basic_auth()):
            return Response(
                "Anmeldung erforderlich",
                401,
                {"WWW-Authenticate": 'Basic realm="Pokémon 30th Control Center", charset="UTF-8"'},
            )
        return fn(*args, **kwargs)
    return wrapped


def _verify_github_oidc(token):
    signing_key = JWKS.get_signing_key_from_jwt(token).key
    claims = jwt.decode(
        token,
        signing_key,
        algorithms=["RS256"],
        audience=OIDC_AUDIENCE,
        issuer=OIDC_ISSUER,
        options={"require": ["exp", "iat", "iss", "aud", "repository", "ref"]},
    )
    if claims.get("repository") != ALLOWED_REPOSITORY:
        raise ValueError("repository not allowed")
    if claims.get("ref") != "refs/heads/main":
        raise ValueError("ref not allowed")
    return claims


def _bearer_token():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return ""
    return header.split(" ", 1)[1].strip()


def _machine_claims():
    token = _bearer_token()
    if not token:
        raise PermissionError("missing bearer token")
    if MONITOR_SYNC_SECRET and hmac.compare_digest(token, MONITOR_SYNC_SECRET):
        return {"repository": "railway-monitor", "run_id": "railway"}
    return _verify_github_oidc(token)


@app.after_request
def security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/health")
def service_health():
    return jsonify({"ok": True})


@app.get("/magic/<token>")
def magic_login(token):
    if not hmac.compare_digest(token, MAGIC_TOKEN):
        return Response("Ungültiger Zugang", 403)
    session.clear()
    session["control_center_auth"] = True
    session.permanent = True
    return redirect("/", code=302)


@app.get("/logout")
def logout():
    session.clear()
    return Response("Abgemeldet", 200)


def _read_monitor_lock():
    try:
        data = json.loads(MONITOR_LOCK_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


@app.post("/api/monitor-lock/acquire")
def acquire_monitor_lock():
    try:
        _machine_claims()
    except PermissionError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 401
    except Exception as exc:
        return jsonify({"ok": False, "error": f"invalid machine token: {exc}"}), 403

    payload = request.get_json(silent=True) or {}
    token = str(payload.get("token") or "").strip()
    mode = str(payload.get("mode") or "unknown").strip()[:32]
    if not token or len(token) > 128:
        return jsonify({"ok": False, "error": "invalid lock token"}), 400
    try:
        ttl = max(60, min(int(payload.get("ttl") or 900), 900))
    except Exception:
        ttl = 900

    now = int(time.time())
    with MONITOR_LOCK_GUARD:
        current = _read_monitor_lock()
        current_token = str(current.get("token") or "")
        current_expires = int(current.get("expires_at") or 0)
        if current_token and current_expires > now and current_token != token:
            return jsonify({
                "ok": False,
                "busy": True,
                "mode": current.get("mode", "unknown"),
                "expires_at": current_expires,
            }), 409

        lock = {
            "token": token,
            "mode": mode,
            "acquired_at": now,
            "expires_at": now + ttl,
        }
        MONITOR_LOCK_FILE.write_text(json.dumps(lock, ensure_ascii=False), encoding="utf-8")
        return jsonify({"ok": True, **lock})


@app.post("/api/monitor-lock/release")
def release_monitor_lock():
    try:
        _machine_claims()
    except PermissionError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 401
    except Exception as exc:
        return jsonify({"ok": False, "error": f"invalid machine token: {exc}"}), 403

    payload = request.get_json(silent=True) or {}
    token = str(payload.get("token") or "").strip()
    if not token:
        return jsonify({"ok": False, "error": "missing lock token"}), 400

    with MONITOR_LOCK_GUARD:
        current = _read_monitor_lock()
        if str(current.get("token") or "") != token:
            return jsonify({"ok": True, "released": False})
        try:
            MONITOR_LOCK_FILE.unlink(missing_ok=True)
        except TypeError:
            if MONITOR_LOCK_FILE.exists():
                MONITOR_LOCK_FILE.unlink()
        return jsonify({"ok": True, "released": True})


@app.get("/api/monitor-state")
def monitor_state():
    try:
        _machine_claims()
    except PermissionError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 401
    except Exception as exc:
        return jsonify({"ok": False, "error": f"invalid machine token: {exc}"}), 403
    return jsonify({"ok": True, "status": _status(), "health": _health()})


@app.post("/api/update")
def update_snapshot():
    try:
        claims = _machine_claims()
    except PermissionError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 401
    except Exception as exc:
        return jsonify({"ok": False, "error": f"invalid machine token: {exc}"}), 403

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("status"), dict):
        return jsonify({"ok": False, "error": "status payload missing"}), 400

    status = payload["status"]
    health = payload.get("health")
    if not isinstance(health, dict):
        health = _derive_health(status)

    index_html = payload.get("index_html")
    if index_html is not None:
        if not isinstance(index_html, str) or "<html" not in index_html.lower() or "</html" not in index_html.lower():
            return jsonify({"ok": False, "error": "invalid index_html payload"}), 400
        UI_FILE.write_text(index_html, encoding="utf-8")

    STATUS_FILE.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    HEALTH_FILE.write_text(json.dumps(health, ensure_ascii=False, indent=2), encoding="utf-8")
    return jsonify({
        "ok": True,
        "repository": claims.get("repository"),
        "run_id": claims.get("run_id"),
        "products": len(status.get("products", {})),
        "catalog_products": len(status.get("catalog", {})),
        "shops": len(status.get("shops", {})),
        "ui_updated": isinstance(index_html, str),
    })


@app.get("/")
@login_required
def index():
    ui = UI_FILE if UI_FILE.exists() else APP_DIR / "index.html"
    return send_file(ui, mimetype="text/html")


@app.get("/status.json")
@login_required
def status_json():
    return jsonify(_status())


@app.get("/monitor_health.json")
@login_required
def health_json():
    return jsonify(_health())


@app.get("/manifest.webmanifest")
@login_required
def manifest():
    return jsonify({
        "name": "Pokémon 30th Control Center",
        "short_name": "30th Control",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#08111f",
        "theme_color": "#08111f",
        "description": "Privates Pokémon 30th Control Center",
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    app.run(host="0.0.0.0", port=port)
