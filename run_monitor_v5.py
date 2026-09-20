import json
import os
import threading
import time
from pathlib import Path

import run_monitor_v4


monitor = run_monitor_v4.monitor
HEALTH_FILE = Path("monitor_health.json")


# ---------------------------------------------------------------------------
# Detail-page health: allow_empty=True is valid when a shop genuinely has no
# matching 30th products. It must not hide the different case where matching
# product URLs were found but every product-page request failed.
# ---------------------------------------------------------------------------
_detail_lock = threading.Lock()
_detail_stats = {}
_base_inspect_product = monitor.inspect_product


def _stat(shop_id):
    with _detail_lock:
        return _detail_stats.setdefault(shop_id, {"attempts": 0, "failures": 0})


def _inspect_product_with_health(shop, url, link_title):
    shop_id = shop.get("id", "")
    with _detail_lock:
        stats = _detail_stats.setdefault(shop_id, {"attempts": 0, "failures": 0})
        stats["attempts"] += 1
    try:
        return _base_inspect_product(shop, url, link_title)
    except Exception:
        with _detail_lock:
            stats = _detail_stats.setdefault(shop_id, {"attempts": 0, "failures": 0})
            stats["failures"] += 1
        raise


monitor.inspect_product = _inspect_product_with_health

_base_process_shop = monitor.process_shop


def _process_shop_with_health(shop, shop_old, known_product_urls=None):
    shop_id = shop.get("id", "")
    with _detail_lock:
        _detail_stats[shop_id] = {"attempts": 0, "failures": 0}

    result = _base_process_shop(shop, shop_old, known_product_urls=known_product_urls)

    with _detail_lock:
        stats = dict(_detail_stats.get(shop_id, {}))

    attempts = int(stats.get("attempts", 0))
    failures = int(stats.get("failures", 0))

    # If every attempted product page failed and no catalog/listing fallback
    # produced a usable product, the shop was reachable only at discovery
    # level. Treat that run as failed instead of allow_empty=True success.
    if (
        result.get("successful")
        and attempts > 0
        and failures == attempts
        and not result.get("products")
        and not shop.get("listing_only")
    ):
        error = f"{failures}/{attempts} gefundene Produktseiten konnten nicht geprüft werden"
        previous_failures = int((shop_old or {}).get("failures", 0)) + 1
        status = dict(result.get("status") or {})
        status.update(
            {
                "name": shop.get("name", shop_id),
                "ok": False,
                "failures": previous_failures,
                "last_error": error,
                "last_failure": int(time.time()),
                "product_count": int((shop_old or {}).get("product_count", 0)),
            }
        )
        if shop_old and "last_success" in shop_old:
            status["last_success"] = shop_old["last_success"]
        else:
            status.pop("last_success", None)

        result["successful"] = False
        result["recovered"] = False
        result["products"] = {}
        result["status"] = status
        print(f"[{shop.get('name', shop_id)}] SHOP-FEHLER ({previous_failures}): {error}")

    return result


monitor.process_shop = _process_shop_with_health


# ---------------------------------------------------------------------------
# PREORDER alerts: V4 already alerts when an existing product transitions to
# PREORDER. V5 adds the missing case: a completely new product first appears
# already orderable as PREORDER.
# ---------------------------------------------------------------------------
_base_v4_main = monitor.main


def _send_new_preorder_alerts(before, after):
    if not before:
        return
    for url, product in after.items():
        if url in before or product.get("state") != "PREORDER":
            continue
        try:
            monitor.send_ntfy(
                "🟣 Neues 30th Celebration Produkt – Vorbestellung",
                monitor.format_message(product, "NEUES PRODUKT – VORBESTELLUNG JETZT MÖGLICH"),
                product.get("url") or url,
            )
            print("NTFY: Neues PREORDER-Produkt", product.get("url") or url)
        except Exception as exc:
            print("NTFY-Fehler (neues Preorder):", exc)


def _write_health(mode, process_error=None):
    status = monitor.load_status()
    shop_status = status.get("shops", {})
    selected = list(monitor.SHOPS)

    successful = []
    failed = []
    for shop in selected:
        entry = shop_status.get(shop["id"], {})
        item = {
            "id": shop["id"],
            "name": shop["name"],
            "error": entry.get("last_error", "") if isinstance(entry, dict) else "",
        }
        if isinstance(entry, dict) and entry.get("ok") is True:
            successful.append(item)
        else:
            if not item["error"]:
                item["error"] = "kein erfolgreicher Status für diesen Lauf"
            failed.append(item)

    total = len(selected)
    ok_count = len(successful)
    ratio = (ok_count / total) if total else 0.0

    if process_error or ok_count == 0 or ratio < 0.5:
        health = "FAILED"
    elif failed:
        health = "DEGRADED"
    else:
        health = "OK"

    payload = {
        "health": health,
        "mode": mode,
        "total_shops": total,
        "successful_shops": ok_count,
        "failed_shops": len(failed),
        "success_ratio": round(ratio, 4),
        "products": len(status.get("products", {})),
        "failed": failed,
        "process_error": str(process_error or ""),
    }
    HEALTH_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"MONITOR-HEALTH: {health} | Modus={mode} | "
        f"Shops={ok_count}/{total} | Produkte={payload['products']}"
    )


def main():
    mode = os.environ.get("MONITOR_MODE", "full").strip().lower()
    run_monitor_v4._apply_mode(mode)

    # Normalize first so canonical URL cleanup cannot look like a new product.
    run_monitor_v4._normalize_status_file()
    before = monitor.load_status().get("products", {})

    process_error = None
    try:
        _base_v4_main()
        after = monitor.load_status().get("products", {})
        _send_new_preorder_alerts(before, after)
    except Exception as exc:
        process_error = exc
        raise
    finally:
        _write_health(mode, process_error=process_error)


if __name__ == "__main__":
    main()
