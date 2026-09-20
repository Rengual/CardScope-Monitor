import base64
import hashlib
import hmac
import html
import json
import os
import secrets
import threading
import time
import urllib.parse
import urllib.request
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CONTROL_USER = os.environ.get("CONTROL_CENTER_USER", "").strip()
CONTROL_PASSWORD = os.environ.get("CONTROL_CENTER_PASSWORD", "")
GITHUB_TOKEN = os.environ.get("GITHUB_READ_TOKEN", "").strip()
GITHUB_REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "Rengual/Cardsrfun-monitor").strip()
GITHUB_BRANCH = os.environ.get("GITHUB_BRANCH", "main").strip()
PORT = int(os.environ.get("PORT", "8080"))
CACHE_SECONDS = max(5, int(os.environ.get("CONTROL_CENTER_CACHE_SECONDS", "30")))

_session_seed = os.environ.get("CONTROL_CENTER_SESSION_SECRET", "")
if _session_seed:
    SESSION_KEY = hashlib.sha256(_session_seed.encode("utf-8")).digest()
else:
    SESSION_KEY = hashlib.sha256((CONTROL_PASSWORD + secrets.token_hex(32)).encode("utf-8")).digest()

_cache_lock = threading.Lock()
_cache = {}
_fail_lock = threading.Lock()
_login_failures = {}


def _configured():
    return bool(CONTROL_USER and CONTROL_PASSWORD and GITHUB_TOKEN)


def _github_file(path):
    now = time.monotonic()
    cache_key = f"{GITHUB_BRANCH}:{path}"
    with _cache_lock:
        item = _cache.get(cache_key)
        if item and now - item["ts"] < CACHE_SECONDS:
            return item["value"]

    repo_parts = GITHUB_REPOSITORY.split("/", 1)
    if len(repo_parts) != 2:
        raise RuntimeError("GITHUB_REPOSITORY muss owner/repo sein")
    owner_repo = "/".join(urllib.parse.quote(part, safe="") for part in repo_parts)
    encoded_path = "/".join(urllib.parse.quote(part, safe="") for part in path.split("/"))
    ref = urllib.parse.quote(GITHUB_BRANCH, safe="")
    url = f"https://api.github.com/repos/{owner_repo}/contents/{encoded_path}?ref={ref}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {GITHUB_TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Pokemon-30th-Control-Center",
        },
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    content = payload.get("content", "")
    if payload.get("encoding") != "base64" or not content:
        raise RuntimeError(f"GitHub lieferte {path} nicht als Dateiinhalt")
    value = base64.b64decode(content).decode("utf-8")
    with _cache_lock:
        _cache[cache_key] = {"ts": now, "value": value}
    return value


def _status():
    return json.loads(_github_file("status.json"))


def _dashboard():
    return _github_file("dashboard/index.html")


def _health(status):
    shops = status.get("shops", {}) if isinstance(status, dict) else {}
    products = status.get("products", {}) if isinstance(status, dict) else {}
    failed = []
    successful = 0
    latest = 0
    for shop_id, entry in shops.items():
        entry = entry if isinstance(entry, dict) else {}
        latest = max(latest, int(entry.get("last_success") or 0), int(entry.get("last_failure") or 0))
        if entry.get("ok") is True:
            successful += 1
        else:
            failed.append({
                "id": shop_id,
                "name": entry.get("name", shop_id),
                "error": entry.get("last_error", "kein erfolgreicher Status"),
            })
    total = len(shops)
    ratio = successful / total if total else 0.0
    if total and successful == total:
        state = "OK"
    elif not total or ratio < 0.5:
        state = "FAILED"
    else:
        state = "DEGRADED"
    return {
        "health": state,
        "mode": "private-live",
        "total_shops": total,
        "successful_shops": successful,
        "failed_shops": len(failed),
        "success_ratio": round(ratio, 4),
        "products": len(products),
        "failed": failed,
        "latest_shop_timestamp": latest,
    }


def _sign_session(username, expires):
    message = f"{username}|{expires}".encode("utf-8")
    signature = hmac.new(SESSION_KEY, message, hashlib.sha256).hexdigest()
    raw = f"{username}|{expires}|{signature}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _verify_session(token):
    try:
        raw = base64.urlsafe_b64decode(token.encode("ascii")).decode("utf-8")
        username, exp_text, signature = raw.rsplit("|", 2)
        expires = int(exp_text)
        if expires < int(time.time()) or username != CONTROL_USER:
            return False
        expected = hmac.new(
            SESSION_KEY, f"{username}|{expires}".encode("utf-8"), hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(signature, expected)
    except Exception:
        return False


def _client_ip(handler):
    forwarded = handler.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    return forwarded or handler.client_address[0]


def _login_allowed(ip):
    now = time.time()
    with _fail_lock:
        attempts = [stamp for stamp in _login_failures.get(ip, []) if now - stamp < 900]
        _login_failures[ip] = attempts
        return len(attempts) < 8


def _record_failure(ip):
    with _fail_lock:
        _login_failures.setdefault(ip, []).append(time.time())


def _clear_failures(ip):
    with _fail_lock:
        _login_failures.pop(ip, None)


LOGIN_PAGE = """<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><meta name="theme-color" content="#08111f"><title>30th Control Center – Login</title>
<style>*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:radial-gradient(circle at top,#102744,#08111f 45%,#050b14);color:#f4f7fb;font:15px system-ui,-apple-system,sans-serif}.box{width:min(92vw,390px);background:#0f1b2d;border:1px solid #243852;border-radius:20px;padding:28px;box-shadow:0 20px 70px #0008}h1{font-size:22px;margin:0 0 6px}.muted{color:#91a4bd;margin:0 0 22px}.error{background:#481b25;color:#ffd6dc;border:1px solid #7c2e3d;padding:10px 12px;border-radius:10px;margin-bottom:14px}label{display:block;color:#b6c5d8;font-size:12px;margin:12px 0 6px}input{width:100%;padding:12px;border-radius:10px;border:1px solid #2c4360;background:#091523;color:white;font:inherit;outline:none}input:focus{border-color:#63a8ff}button{width:100%;margin-top:18px;padding:12px;border:0;border-radius:10px;background:#63a8ff;color:#07101d;font-weight:800;font:inherit;cursor:pointer}.lock{font-size:34px;margin-bottom:14px}</style></head>
<body><form class="box" method="post" action="/login"><div class="lock">🔒</div><h1>Pokémon 30th Control Center</h1><p class="muted">Privater Zugriff</p>__ERROR__<label>Benutzername</label><input name="username" autocomplete="username" required autofocus><label>Passwort</label><input name="password" type="password" autocomplete="current-password" required><button type="submit">Anmelden</button></form></body></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "Pokemon30Control/1.0"

    def log_message(self, fmt, *args):
        print(f"{self.address_string()} - {fmt % args}")

    def _security_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )

    def _send(self, status, body=b"", content_type="text/plain; charset=utf-8", extra_headers=None):
        self.send_response(status)
        self._security_headers()
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status, value):
        self._send(
            status,
            json.dumps(value, ensure_ascii=False).encode("utf-8"),
            "application/json; charset=utf-8",
        )

    def _cookie_token(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            morsel = cookie.get("cc_session")
            return morsel.value if morsel else ""
        except Exception:
            return ""

    def _authenticated(self):
        return _verify_session(self._cookie_token())

    def _redirect(self, location, headers=None):
        merged = {"Location": location}
        merged.update(headers or {})
        self._send(HTTPStatus.SEE_OTHER, b"", extra_headers=merged)

    def _login_page(self, error=""):
        error_block = f'<div class="error">{html.escape(error)}</div>' if error else ""
        self._send(
            HTTPStatus.OK,
            LOGIN_PAGE.replace("__ERROR__", error_block).encode("utf-8"),
            "text/html; charset=utf-8",
        )

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/healthz":
            self._json(HTTPStatus.OK, {"ok": True})
            return
        if not _configured():
            self._send(HTTPStatus.SERVICE_UNAVAILABLE, b"Control Center ist noch nicht konfiguriert.")
            return
        if path == "/login":
            if self._authenticated():
                self._redirect("/")
            else:
                self._login_page()
            return
        if path == "/logout":
            self._redirect(
                "/login",
                {"Set-Cookie": "cc_session=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict"},
            )
            return
        if not self._authenticated():
            self._redirect("/login")
            return
        try:
            if path in ("/", "/index.html"):
                self._send(HTTPStatus.OK, _dashboard().encode("utf-8"), "text/html; charset=utf-8")
                return
            if path == "/status.json":
                self._json(HTTPStatus.OK, _status())
                return
            if path == "/monitor_health.json":
                self._json(HTTPStatus.OK, _health(_status()))
                return
        except Exception as exc:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": str(exc), "health": "FAILED"})
            return
        self._send(HTTPStatus.NOT_FOUND, b"Nicht gefunden")

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        if path != "/login":
            self._send(HTTPStatus.NOT_FOUND, b"Nicht gefunden")
            return
        if not _configured():
            self._send(HTTPStatus.SERVICE_UNAVAILABLE, b"Control Center ist noch nicht konfiguriert.")
            return
        ip = _client_ip(self)
        if not _login_allowed(ip):
            self._send(HTTPStatus.TOO_MANY_REQUESTS, b"Zu viele fehlgeschlagene Anmeldeversuche.")
            return
        try:
            length = min(int(self.headers.get("Content-Length", "0")), 16_384)
            data = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
            username = data.get("username", [""])[0]
            password = data.get("password", [""])[0]
        except Exception:
            username = password = ""
        if not (
            hmac.compare_digest(username, CONTROL_USER)
            and hmac.compare_digest(password, CONTROL_PASSWORD)
        ):
            _record_failure(ip)
            self._login_page("Benutzername oder Passwort ist falsch.")
            return
        _clear_failures(ip)
        lifetime = 60 * 60 * 24 * 30
        expires = int(time.time()) + lifetime
        token = _sign_session(CONTROL_USER, expires)
        cookie = f"cc_session={token}; Path=/; Max-Age={lifetime}; HttpOnly; Secure; SameSite=Strict"
        self._redirect("/", {"Set-Cookie": cookie})


def main():
    print(f"Private Control Center startet auf 0.0.0.0:{PORT}")
    if not _configured():
        print("WARNUNG: CONTROL_CENTER_USER, CONTROL_CENTER_PASSWORD und GITHUB_READ_TOKEN muessen gesetzt sein.")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
