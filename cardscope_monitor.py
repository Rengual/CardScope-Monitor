"""CardScope wrapper for the clean baseline monitor.

Keeps only state synchronization, reliable notification delivery, and a short-
lived renewable run lock. Shop monitoring itself stays in the clean sequential
baseline without fallback workers or retry chains.
"""
import hashlib
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

import requests

CONTROL_CENTER_URL = os.environ.get("CONTROL_CENTER_URL", "").strip().rstrip("/")
if not CONTROL_CENTER_URL:
    raise SystemExit("CONTROL_CENTER_URL must point to the deployed CardScope Monitor Worker")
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
SUPPORTED_CURRENCIES = {"EUR", "CHF", "PLN", "GBP", "USD", "CAD", "DKK", "SEK", "NOK"}

# Historical Railway-specific block observations do not automatically apply to GitHub Actions.
# Keep this empty until a retailer block is verified from the new runtime.
KNOWN_EXTERNAL_BLOCKS = {}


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
        requests.post(
            f"{CONTROL_CENTER_URL}/api/monitor-lock/release",
            headers=AUTH_HEADERS,
            json={"token": token},
            timeout=(5, 15),
        ).raise_for_status()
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
    remote_status = payload.get("status")
    if (isinstance(remote_status, dict) and isinstance(remote_status.get("products"), dict)
            and isinstance(remote_status.get("shops"), dict)):
        # On the first Cloudflare run, seed D1 from the checked-in snapshot
        # rather than replacing the existing monitor history with an empty state.
        if not remote_status.get("products") and not remote_status.get("shops"):
            local_status = _read_status_file()
            if isinstance(local_status.get("products"), dict) and isinstance(local_status.get("shops"), dict):
                seed = requests.post(
                    f"{CONTROL_CENTER_URL}/api/update",
                    headers=AUTH_HEADERS,
                    json={"status": local_status, "index_html": Path("private_dashboard/index.html").read_text(encoding="utf-8")},
                    timeout=(5, 30),
                )
                seed.raise_for_status()
                print("CardScope: vorhandenen Repository-Status erstmals nach D1 übernommen", flush=True)
                return local_status
        _write_status_file(remote_status)
        return remote_status
    raise RuntimeError("Control Center lieferte keinen gültigen Monitorstatus; Lauf abgebrochen")


def publish_state():
    status = _read_status_file()
    health = json.loads(Path("monitor_health.json").read_text(encoding="utf-8"))
    health["last_run_at"] = int(time.time())
    Path("monitor_health.json").write_text(json.dumps(health, ensure_ascii=False, indent=2), encoding="utf-8")
    index_html = Path("private_dashboard/index.html").read_text(encoding="utf-8")
    r = requests.post(
        f"{CONTROL_CENTER_URL}/api/update",
        headers=AUTH_HEADERS,
        json={"status": status, "health": health, "index_html": index_html},
        timeout=(5, 30),
    )
    r.raise_for_status()
    payload = r.json()
    print(f"CardScope aktualisiert: {payload.get('shops')} Shops, {payload.get('products')} Produkte", flush=True)


def classify_known_external_blocks():
    """Separate verified retailer/network blocks from genuine monitor failures."""
    status = _read_status_file()
    shops = status.get("shops", {}) if isinstance(status.get("shops"), dict) else {}
    try:
        health = json.loads(Path("monitor_health.json").read_text(encoding="utf-8"))
    except Exception:
        return

    # Clear historical Railway-only labels; the GitHub Actions egress must be
    # evaluated independently before any retailer is called externally blocked.
    for shop in shops.values():
        if isinstance(shop, dict):
            shop.pop("external_blocked", None)
            shop.pop("block_reason", None)
            shop.pop("block_http_status", None)

    blocked = []
    for shop_id, expected_status in KNOWN_EXTERNAL_BLOCKS.items():
        shop = shops.get(shop_id)
        if not isinstance(shop, dict) or shop.get("ok"):
            continue
        error = str(shop.get("last_error") or "")
        codes = re.findall(r"\b(\d{3}) Client Error\b", error)
        if not codes or any(code != expected_status for code in codes):
            continue
        shop["external_blocked"] = True
        shop["block_reason"] = "BLOCKED_BY_RETAILER"
        shop["block_http_status"] = int(expected_status)
        blocked.append({
            "id": shop_id,
            "name": shop.get("name") or shop_id,
            "reason": "BLOCKED_BY_RETAILER",
            "http_status": int(expected_status),
            "error": error,
        })

    failed = []
    for shop_id, shop in shops.items():
        if not isinstance(shop, dict) or shop.get("ok") or shop.get("external_blocked"):
            continue
        failed.append({
            "id": shop_id,
            "name": shop.get("name") or shop_id,
            "error": str(shop.get("last_error") or ""),
        })

    health["blocked_shops"] = len(blocked)
    health["blocked"] = blocked
    health["failed_shops"] = len(failed)
    health["failed"] = failed
    # Coverage is still incomplete while a retailer blocks us, so keep the
    # overall state degraded; the important distinction is external block vs.
    # an actual monitor failure.
    health["health"] = "DEGRADED" if blocked or failed else "OK"

    _write_status_file(status)
    Path("monitor_health.json").write_text(json.dumps(health, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"SHOPSTATUS: {len(blocked)} extern blockiert | {len(failed)} echte Monitorfehler",
        flush=True,
    )


def notify_recovered_external_blocks(previous_status, monitor_module):
    """Send one alert when a previously GitHub-Actions-blocked retailer is reachable again."""
    previous_shops = previous_status.get("shops", {}) if isinstance(previous_status, dict) else {}
    current_status = _read_status_file()
    current_shops = current_status.get("shops", {}) if isinstance(current_status.get("shops"), dict) else {}

    for shop_id in KNOWN_EXTERNAL_BLOCKS:
        old_shop = previous_shops.get(shop_id)
        new_shop = current_shops.get(shop_id)
        if not isinstance(old_shop, dict) or not isinstance(new_shop, dict):
            continue
        if old_shop.get("external_blocked") is not True or new_shop.get("ok") is not True:
            continue

        name = str(new_shop.get("name") or old_shop.get("name") or shop_id)
        message = (
            f"{name}\n"
            "Direkter Zugriff ist wieder möglich.\n"
            "Der Shop wird wieder vollständig überwacht."
        )
        click_url = str(new_shop.get("discovery_url") or "").strip() or None
        try:
            monitor_module.send_ntfy("CardScope Monitor", message, click_url=click_url)
            print(f"NTFY: Händler wieder erreichbar | {name}", flush=True)
        except Exception as exc:
            print(f"NTFY FEHLER | Händler wieder erreichbar | {name} | {exc}", flush=True)


def audit_listing_quality(log_products=False):
    """Log only actionable listing-data anomalies from the completed full run."""
    status = _read_status_file()
    products = status.get("products", {}) if isinstance(status.get("products"), dict) else {}
    issues = []
    for url, product in products.items():
        if not isinstance(product, dict):
            continue
        if log_products:
            # One snapshot per detector migration for comparison with retailer
            # pages. Only public product fields, never credentials or tokens.
            fields = ("shop_id", "title", "url", "state", "price", "currency",
                      "packaging", "pack_quantity", "language", "stale", "last_checked")
            print("LISTING_AUDIT " + json.dumps({key: product.get(key) for key in fields}, ensure_ascii=False), flush=True)
        state = str(product.get("state") or "UNKNOWN")
        price = str(product.get("price") or "").strip()
        price_pending = bool(product.get("price_pending"))
        currency = str(product.get("currency") or "").strip().upper()
        available = bool(product.get("available"))
        packaging = str(product.get("packaging") or "SINGLE")
        quantity = int(product.get("pack_quantity", 1) or 0)
        title = str(product.get("title") or "")
        flags = []
        if state == "UNKNOWN":
            flags.append("state=UNKNOWN")
        if not price and not price_pending:
            flags.append("price=missing")
        elif price and not currency:
            flags.append("currency=missing")
        elif price and currency not in SUPPORTED_CURRENCIES:
            flags.append(f"currency=unexpected:{currency}")
        if available != (state in {"IN_STOCK", "PREORDER"}):
            flags.append("available-mismatch")
        if packaging == "CASE" and quantity <= 0:
            flags.append("case-quantity=unknown")
        if flags:
            issues.append((product.get("shop") or product.get("shop_id") or "?", flags, title, url))

    print(f"DATENAUDIT: {len(issues)} auffällige Listings von {len(products)}", flush=True)
    for shop, flags, title, url in issues:
        print(f"DATENAUDIT | {shop} | {','.join(flags)} | {title} | {url}", flush=True)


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


def _send_via_control_center(title, message, click_url=None):
    """Use the existing authenticated control-center connection as ntfy relay."""
    r = requests.post(
        f"{CONTROL_CENTER_URL}/api/notify",
        headers=AUTH_HEADERS,
        json={"title": title, "message": message, "click_url": click_url or ""},
        timeout=(5, 45),
    )
    r.raise_for_status()
    payload = r.json()
    if payload.get("ok") is not True:
        raise RuntimeError(payload.get("error") or "ntfy relay rejected notification")
    return payload


def install_reliable_ntfy(monitor_module):
    """Queue real alerts if the relay is unavailable and retry next cron run."""
    status = _read_status_file()
    existing = status.get("_ntfy_pending", [])
    pending = [item for item in existing if isinstance(item, dict)] if isinstance(existing, list) else []

    previous = list(pending)
    pending.clear()
    for item in previous:
        try:
            _send_via_control_center(
                str(item.get("title") or "CardScope Monitor"),
                str(item.get("message") or ""),
                click_url=item.get("click_url") or None,
            )
            print("NTFY: ausstehende Benachrichtigung nachgeliefert", flush=True)
        except Exception as exc:
            pending.append(item)
            print(f"NTFY: Nachlieferung noch nicht möglich | {exc}", flush=True)

    def reliable_send(title, message, click_url=None):
        try:
            return _send_via_control_center(title, message, click_url=click_url)
        except Exception:
            pending.append({"title": title, "message": message, "click_url": click_url or ""})
            raise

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



def audit_live_catalog():
    """Rebuild and report the full multi-game catalog from this completed run."""
    import tcg_catalog

    status = _read_status_file()
    audited, rejected = tcg_catalog.enrich_status(status)
    _write_status_file(audited)
    franchise_counts = audited.get("catalog_meta", {}).get("franchise_counts", {})
    groups = audited.get("catalog", {})
    report = {"listings": len(audited.get("products", {})), "groups": len(groups),
              "franchise_listings": franchise_counts, "rejected": len(rejected)}
    print("LIVE_CATALOG_AUDIT " + json.dumps(report, ensure_ascii=False, sort_keys=True), flush=True)
    for franchise in ("POKEMON", "LORCANA", "ONE_PIECE"):
        count = sum(1 for group in groups.values() if group.get("franchise") == franchise)
        print(f"LIVE_CATALOG_AUDIT {franchise.lower()}_groups={count}", flush=True)
    if rejected:
        print("LIVE_CATALOG_AUDIT rejected_sample=" + json.dumps(rejected[:10], ensure_ascii=False), flush=True)
    inconsistent = [key for key, group in groups.items()
                    if int(group.get("listing_count", -1)) != len(group.get("listings", []))
                    or not group.get("official_product") or not group.get("sealed")]
    if inconsistent:
        print("::warning::LIVE_CATALOG_AUDIT inconsistent_groups=" + json.dumps(inconsistent), flush=True)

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
        previous_status = load_remote_state()
        import monitor
        pending = install_reliable_ntfy(monitor)
        monitor.main()
        audit_live_catalog()
        classify_known_external_blocks()
        notify_recovered_external_blocks(previous_status, monitor)
        audit_listing_quality(log_products=previous_status.get("detection_version") != monitor.DETECTION_VERSION)
        persist_ntfy_pending(pending)
        publish_state()
    finally:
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
