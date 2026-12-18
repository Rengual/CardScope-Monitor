const BRAND = "CardScope Monitor";
const SESSION_COOKIE = "cardscope_session";
const SESSION_SECONDS = 60 * 60 * 24 * 180;

export default {
  async fetch(request, env) {
    try {
      return await handle(request, env);
    } catch (error) {
      console.error("CardScope request failed", error);
      return json({ ok: false, error: "internal server error" }, 500);
    }
  },

};

async function handle(request, env) {
  const url = new URL(request.url);
  const path = url.pathname;
  const method = request.method.toUpperCase();

  if (path === "/health" && method === "GET") {
    return json({
      ok: true,
      service: BRAND,
      bindings: {
        DB: !!env.DB,
        CC_USER: !!env.CC_USER,
        CC_PASSWORD: !!env.CC_PASSWORD,
        MONITOR_SYNC_SECRET: !!env.MONITOR_SYNC_SECRET,
        NTFY_TOPIC: !!env.NTFY_TOPIC,
        GITHUB_TOKEN: !!env.GITHUB_TOKEN,
      },
    });
  }

  if (path === "/api/cron/trigger" && method === "POST") {
    const auth = await machineAuth(request, env);
    if (auth) return auth;
    if (!env.GITHUB_TOKEN) return json({ ok: false, error: "GITHUB_TOKEN secret is missing" }, 503);
    const response = await fetch(
      "https://api.github.com/repos/Rengual/CardScope-Monitor/actions/workflows/cardscope-monitor.yml/dispatches",
      {
        method: "POST",
        headers: {
          "Accept": "application/vnd.github+json",
          "Authorization": "Bearer " + env.GITHUB_TOKEN,
          "X-GitHub-Api-Version": "2022-11-28",
          "Content-Type": "application/json",
          "User-Agent": "CardScope-Monitor-cron-job-org"
        },
        body: JSON.stringify({ ref: "main" })
      }
    );
    if (!response.ok) {
      const detail = await response.text();
      console.error("cron-job.org dispatch failed:", response.status, detail);
      return json({ ok: false, error: "GitHub dispatch failed", status: response.status }, 502);
    }
    return json({ ok: true, dispatched: true, workflow: "cardscope-monitor.yml" }, 202);
  }

  if (!env.DB) return json({ ok: false, error: "D1 binding DB is missing" }, 500);
  if (!env.CC_PASSWORD || !env.MONITOR_SYNC_SECRET) {
    return json({ ok: false, error: "Worker secrets are not configured" }, 503);
  }

  if (path.startsWith("/magic/") && method === "GET") {
    const expected = await sha256Hex("pokemon-30th-magic:" + env.CC_PASSWORD);
    if (!constantTimeEqual(path.slice("/magic/".length), expected)) {
      return text("Invalid login link", 403);
    }
    const expiry = Math.floor(Date.now() / 1000) + SESSION_SECONDS;
    const value = String(expiry);
    const signature = await sign(value, env.CC_PASSWORD);
    return new Response(null, {
      status: 302,
      headers: {
        Location: "/",
        "Set-Cookie": cookieHeader(value + "." + signature, SESSION_SECONDS),
        ...securityHeaders(),
      },
    });
  }

  if (path === "/logout" && method === "GET") {
    return new Response("Abgemeldet", {
      status: 200,
      headers: { "Set-Cookie": cookieHeader("", 0), ...securityHeaders() },
    });
  }

  if (path === "/api/monitor-lock/acquire" && method === "POST") {
    const auth = await machineAuth(request, env);
    if (auth) return auth;
    const payload = await readJson(request);
    if (!payload || typeof payload !== "object") return json({ ok: false, error: "invalid JSON body" }, 400);
    const token = String(payload.token || "").trim();
    const mode = String(payload.mode || "unknown").trim().slice(0, 32);
    if (!token || token.length > 128) return json({ ok: false, error: "invalid lock token" }, 400);
    let ttl;
    try { ttl = Math.max(60, Math.min(Number.parseInt(payload.ttl || 900, 10), 900)); }
    catch { ttl = 900; }
    if (!Number.isFinite(ttl)) ttl = 900;
    const now = Math.floor(Date.now() / 1000);
    const expires = now + ttl;
    const acquired = await env.DB.prepare(
      "INSERT INTO monitor_lock (id, token, mode, acquired_at, expires_at) VALUES (1, ?, ?, ?, ?) " +
      "ON CONFLICT(id) DO UPDATE SET token=excluded.token, mode=excluded.mode, acquired_at=excluded.acquired_at, expires_at=excluded.expires_at " +
      "WHERE monitor_lock.expires_at <= ? OR monitor_lock.token = ? " +
      "RETURNING token, mode, acquired_at, expires_at"
    ).bind(token, mode, now, expires, now, token).first();

    if (!acquired) {
      const current = await env.DB.prepare(
        "SELECT token, mode, acquired_at, expires_at FROM monitor_lock WHERE id = 1"
      ).first();
      return json({
        ok: false, busy: true, mode: current?.mode || "unknown",
        expires_at: Number(current?.expires_at || 0),
      }, 409);
    }
    return json({ ok: true, ...acquired });
  }

  if (path === "/api/monitor-lock/release" && method === "POST") {
    const auth = await machineAuth(request, env);
    if (auth) return auth;
    const payload = await readJson(request);
    const token = String(payload?.token || "").trim();
    if (!token) return json({ ok: false, error: "missing lock token" }, 400);
    const result = await env.DB.prepare("DELETE FROM monitor_lock WHERE id = 1 AND token = ?")
      .bind(token).run();
    return json({ ok: true, released: Number(result.meta?.changes || 0) > 0 });
  }

  if (path === "/api/monitor-state" && method === "GET") {
    const auth = await machineAuth(request, env);
    if (auth) return auth;
    const status = await readState(env.DB, "status", { products: {}, shops: {}, catalog: {} });
    const savedHealth = await readState(env.DB, "health", null);
    const health = savedHealth && typeof savedHealth === "object" ? savedHealth : deriveHealth(status);
    return json({ ok: true, status, health });
  }

  if (path === "/api/update" && method === "POST") {
    const auth = await machineAuth(request, env);
    if (auth) return auth;
    const payload = await readJson(request);
    if (!payload || typeof payload !== "object" || !payload.status || typeof payload.status !== "object" || Array.isArray(payload.status)) {
      return json({ ok: false, error: "status payload missing" }, 400);
    }
    const status = payload.status;
    const health = payload.health && typeof payload.health === "object" && !Array.isArray(payload.health)
      ? payload.health : deriveHealth(status);
    const now = Math.floor(Date.now() / 1000);
    const statements = [
      env.DB.prepare("INSERT INTO app_state (key, value, updated_at) VALUES ('status', ?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at")
        .bind(JSON.stringify(status), now),
      env.DB.prepare("INSERT INTO app_state (key, value, updated_at) VALUES ('health', ?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at")
        .bind(JSON.stringify(health), now),
    ];
    let uiUpdated = false;
    if (payload.index_html !== undefined) {
      if (typeof payload.index_html !== "string" ||
          !payload.index_html.toLowerCase().includes("<html") ||
          !payload.index_html.toLowerCase().includes("</html>")) {
        return json({ ok: false, error: "invalid index_html payload" }, 400);
      }
      statements.push(
        env.DB.prepare("INSERT INTO app_state (key, value, updated_at) VALUES ('ui_html', ?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at")
          .bind(JSON.stringify(payload.index_html), now)
      );
      uiUpdated = true;
    }
    await env.DB.batch(statements);
    return json({
      ok: true, repository: "cardscope-monitor", run_id: "github-actions",
      products: Object.keys(status.products || {}).length,
      catalog_products: Object.keys(status.catalog || {}).length,
      shops: Object.keys(status.shops || {}).length,
      ui_updated: uiUpdated,
    });
  }

  if (path === "/api/notify" && method === "POST") {
    const auth = await machineAuth(request, env);
    if (auth) return auth;
    const payload = await readJson(request);
    const title = String(payload?.title || BRAND).slice(0, 200);
    const message = String(payload?.message || "");
    const clickUrl = String(payload?.click_url || "").trim();
    if (!message) return json({ ok: false, error: "message missing" }, 400);
    if (!env.NTFY_TOPIC) return json({ ok: false, error: "NTFY_TOPIC not configured" }, 502);
    const headers = { Priority: "urgent" };
    headers.Title = "=?UTF-8?B?" + utf8Base64(title) + "?=";
    if (/^https?:\/\//i.test(clickUrl)) headers.Click = clickUrl;
    let lastError = "ntfy delivery failed";
    for (let attempt = 1; attempt <= 3; attempt++) {
      try {
        const response = await fetch("https://ntfy.sh/" + encodeURIComponent(env.NTFY_TOPIC), {
          method: "POST",
          headers,
          body: message,
        });
        if (!response.ok) throw new Error("ntfy HTTP " + response.status);
        let eventId = "";
        try { eventId = String((await response.json()).id || ""); } catch {}
        return json({ ok: true, attempt, event_id: eventId });
      } catch (error) {
        lastError = String(error?.message || error);
        if (attempt < 3) await new Promise(resolve => setTimeout(resolve, 2000));
      }
    }
    return json({ ok: false, error: lastError }, 502);
  }

  if (path === "/status.json" || path === "/monitor_health.json" ||
      path === "/" || path === "/index.html" || path === "/manifest.webmanifest") {
    const auth = await userAuth(request, env);
    if (!auth) return unauthorized();
    if ((path === "/" || path === "/index.html") && method === "GET") {
      const customHtml = await readState(env.DB, "ui_html", null);
      if (typeof customHtml === "string") {
        return new Response(customHtml, { headers: { "Content-Type": "text/html; charset=utf-8", ...securityHeaders() } });
      }
      const assetUrl = new URL("/index.html", request.url);
      const asset = await env.ASSETS.fetch(new Request(assetUrl, { method: "GET" }));
      const headers = new Headers(asset.headers);
      for (const [key, value] of Object.entries(securityHeaders())) headers.set(key, value);
      return new Response(asset.body, { status: asset.status, headers });
    }
    if (path === "/status.json" && method === "GET") {
      const status = await readState(env.DB, "status", { products: {}, shops: {}, catalog: {} });
      return json(status);
    }
    if (path === "/monitor_health.json" && method === "GET") {
      const status = await readState(env.DB, "status", { products: {}, shops: {}, catalog: {} });
      const saved = await readState(env.DB, "health", null);
      return json(saved && typeof saved === "object" ? saved : deriveHealth(status));
    }
    if (path === "/manifest.webmanifest" && method === "GET") {
      return json({
        name: BRAND, short_name: "CardScope", start_url: "/", display: "standalone",
        background_color: "#08111f", theme_color: "#08111f",
        description: "Privates CardScope Monitor Dashboard",
      });
    }
  }

  return text("Not found", 404);
}

async function machineAuth(request, env) {
  const header = request.headers.get("Authorization") || "";
  if (!header.startsWith("Bearer ")) return json({ ok: false, error: "missing bearer token" }, 401);
  if (!constantTimeEqual(header.slice(7).trim(), env.MONITOR_SYNC_SECRET)) {
    return json({ ok: false, error: "invalid machine token" }, 403);
  }
  return null;
}

async function userAuth(request, env) {
  if (await validSession(request, env)) return true;
  const header = request.headers.get("Authorization") || "";
  if (!header.startsWith("Basic ")) return false;
  try {
    const decoded = new TextDecoder().decode(Uint8Array.from(atob(header.slice(6).trim()), c => c.charCodeAt(0)));
    const split = decoded.indexOf(":");
    if (split < 0) return false;
    const expectedUser = env.CC_USER || "";
    const expectedPassword = env.CC_PASSWORD || "";
    return !!expectedUser && !!expectedPassword &&
      constantTimeEqual(decoded.slice(0, split), expectedUser) &&
      constantTimeEqual(decoded.slice(split + 1), expectedPassword);
  } catch { return false; }
}

async function validSession(request, env) {
  const cookie = request.headers.get("Cookie") || "";
  const part = cookie.split(";").map(v => v.trim()).find(v => v.startsWith(SESSION_COOKIE + "="));
  if (!part) return false;
  const value = decodeURIComponent(part.slice(SESSION_COOKIE.length + 1));
  const split = value.lastIndexOf(".");
  if (split < 0) return false;
  const expiry = value.slice(0, split);
  if (!/^\d+$/.test(expiry) || Number(expiry) < Math.floor(Date.now() / 1000)) return false;
  const expected = await sign(expiry, env.CC_PASSWORD);
  return constantTimeEqual(value.slice(split + 1), expected);
}

async function sign(value, secret) {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const signature = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(value));
  return bytesToHex(new Uint8Array(signature));
}

async function sha256Hex(value) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return bytesToHex(new Uint8Array(digest));
}

function constantTimeEqual(a, b) {
  a = String(a); b = String(b);
  let diff = a.length ^ b.length;
  const length = Math.max(a.length, b.length);
  for (let i = 0; i < length; i++) diff |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0);
  return diff === 0;
}

function bytesToHex(bytes) {
  return [...bytes].map(value => value.toString(16).padStart(2, "0")).join("");
}

function utf8Base64(value) {
  const bytes = new TextEncoder().encode(value);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

function cookieHeader(value, maxAge) {
  return SESSION_COOKIE + "=" + encodeURIComponent(value) +
    "; Path=/; Max-Age=" + maxAge + "; HttpOnly; Secure; SameSite=Strict";
}

function securityHeaders() {
  return {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
  };
}

async function readJson(request) {
  try {
    const length = Number(request.headers.get("Content-Length") || 0);
    if (length > 10 * 1024 * 1024) return null;
    return await request.json();
  } catch { return null; }
}

async function readState(db, key, fallback) {
  const row = await db.prepare("SELECT value FROM app_state WHERE key = ?").bind(key).first();
  if (!row) return fallback;
  try { return JSON.parse(row.value); } catch { return fallback; }
}

function deriveHealth(status) {
  const shops = status && typeof status.shops === "object" ? status.shops : {};
  const failed = [];
  const blocked = [];
  let ok = 0;
  let latest = 0;
  for (const [shopId, raw] of Object.entries(shops)) {
    const item = raw && typeof raw === "object" ? raw : {};
    latest = Math.max(latest, Number(item.last_success || 0), Number(item.last_failure || 0));
    if (item.ok === true) ok++;
    else if (item.external_blocked === true) blocked.push({
      id: shopId, name: item.name || shopId, reason: item.block_reason || "BLOCKED_BY_RETAILER",
      http_status: item.block_http_status ?? null, error: item.last_error || "extern blockiert",
    });
    else failed.push({ id: shopId, name: item.name || shopId, error: item.last_error || "kein erfolgreicher Status" });
  }
  const total = Object.keys(shops).length;
  const ratio = total ? ok / total : 1;
  let health = !total ? "FAILED" : (blocked.length || failed.length) ? (ratio >= 0.5 ? "DEGRADED" : "FAILED") : "OK";
  return {
    health, mode: "cardscope-monitor", total_shops: total, successful_shops: ok,
    blocked_shops: blocked.length, failed_shops: failed.length, tracked_shops: total,
    success_ratio: Number(ratio.toFixed(4)),
    products: Object.keys(status.products || {}).length,
    catalog_products: Object.keys(status.catalog || {}).length,
    blocked, failed, latest_shop_timestamp: latest,
  };
}

function json(value, status = 200) {
  return new Response(JSON.stringify(value), {
    status, headers: { "Content-Type": "application/json; charset=utf-8", ...securityHeaders() },
  });
}

function text(value, status = 200) {
  return new Response(value, { status, headers: { "Content-Type": "text/plain; charset=utf-8", ...securityHeaders() } });
}

function unauthorized() {
  return new Response("Anmeldung erforderlich", {
    status: 401,
    headers: { "WWW-Authenticate": 'Basic realm="CardScope Monitor", charset="UTF-8"', ...securityHeaders() },
  });
}
