import json
import os
from functools import wraps
from pathlib import Path

import jwt
from flask import Flask, Response, jsonify, request, send_file
from jwt import PyJWKClient

APP_DIR = Path(__file__).resolve().parent
REPO_DIR = APP_DIR.parent
DATA_DIR = Path(os.environ.get("CONTROL_CENTER_DATA_DIR", "/tmp/pokemon-30th-control-center"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
STATUS_FILE = DATA_DIR / "status.json"
HEALTH_FILE = DATA_DIR / "monitor_health.json"

OIDC_ISSUER = "https://token.actions.githubusercontent.com"
OIDC_AUDIENCE = "pokemon-30th-control-center"
ALLOWED_REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "Rengual/Cardsrfun-monitor")
JWKS = PyJWKClient("https://token.actions.githubusercontent.com/.well-known/jwks")

app = Flask(__name__)


def _load_json(primary: Path, fallback: Path, default):
    for path in (primary, fallback):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return default


def _status():
    return _load_json(STATUS_FILE, REPO_DIR / "status.json", {"products": {}, "shops": {}})


def _derive_health(status):
    shops = status.get("shops", {}) if isinstance(status, dict) else {}
    failed = []
    ok = 0
    latest = 0
    for shop_id, item in shops.items():
        item = item if isinstance(item, dict) else {}
        latest = max(latest, int(item.get("last_success") or 0), int(item.get("last_failure") or 0))
        if item.get("ok") is True:
            ok += 1
        else:
            failed.append({
                "id": shop_id,
                "name": item.get("name", shop_id),
                "error": item.get("last_error", "kein erfolgreicher Status"),
            })
    total = len(shops)
    ratio = ok / total if total else 0.0
    health = "OK" if total and ok == total else ("FAILED" if not total or ratio < 0.5 else "DEGRADED")
    return {
        "health": health,
        "mode": "private-control-center",
        "total_shops": total,
        "successful_shops": ok,
        "failed_shops": len(failed),
        "success_ratio": round(ratio, 4),
        "products": len(status.get("products", {})) if isinstance(status, dict) else 0,
        "failed": failed,
        "latest_shop_timestamp": latest,
    }


def _health():
    saved = _load_json(HEALTH_FILE, REPO_DIR / "monitor_health.json", None)
    return saved if isinstance(saved, dict) else _derive_health(_status())


def _valid_basic_auth():
    expected_user = os.environ.get("CC_USER", "")
    expected_password = os.environ.get("CC_PASSWORD", "")
    auth = request.authorization
    return bool(expected_user and expected_password and auth and auth.username == expected_user and auth.password == expected_password)


def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not _valid_basic_auth():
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


@app.get("/health")
def service_health():
    return jsonify({"ok": True})


@app.post("/api/update")
def update_snapshot():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return jsonify({"ok": False, "error": "missing bearer token"}), 401
    try:
        claims = _verify_github_oidc(header.split(" ", 1)[1].strip())
    except Exception as exc:
        return jsonify({"ok": False, "error": f"invalid GitHub OIDC token: {exc}"}), 403

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("status"), dict):
        return jsonify({"ok": False, "error": "status payload missing"}), 400

    status = payload["status"]
    health = payload.get("health")
    if not isinstance(health, dict):
        health = _derive_health(status)

    STATUS_FILE.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    HEALTH_FILE.write_text(json.dumps(health, ensure_ascii=False, indent=2), encoding="utf-8")
    return jsonify({
        "ok": True,
        "repository": claims.get("repository"),
        "run_id": claims.get("run_id"),
        "products": len(status.get("products", {})),
        "shops": len(status.get("shops", {})),
    })


@app.get("/")
@login_required
def index():
    return send_file(REPO_DIR / "dashboard" / "index.html", mimetype="text/html")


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
