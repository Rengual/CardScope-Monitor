import json
import os
import re
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import product_catalog
import monitor_engine as engine


monitor = engine.monitor

RETIRED_SHOP_IDS = {
    "spielwarenkroemer", "traderonline", "farmersshop", "vedes", "evocards",
    "hawaiicards", "duoshop", "keepseven", "fantasywelt",
    # Removed because they do not run cleanly/reliably in the monitor.
    "catchyourcards", "cherrytcg", "galaxus", "kaufland", "lootcave",
    "nettoonline", "pocketgames", "pokeelite", "pokegeodude", "pokestorm",
    "tcgdistro", "mueller", "cardgameworld",
}
WATCH_ONLY_SHOP_IDS = set()
monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop.get("id") not in RETIRED_SHOP_IDS]
if hasattr(engine, "ALL_CONFIGURED_SHOP_IDS"):
    engine.ALL_CONFIGURED_SHOP_IDS.difference_update(RETIRED_SHOP_IDS)

for _shop in monitor.SHOPS:
    if _shop.get("id") in {"nosticcards", "pokeelite", "lichcards"}:
        _shop["allow_empty"] = True
        _shop["assume_english"] = True
    if _shop.get("id") in {"tcgdistro", "pocketgames", "catchyourcards"}:
        _shop["reader_fallback"] = True
    if _shop.get("id") == "pokeelite":
        # Collection is reachable from GitHub while detail pages return HTTP 402.
        # Parse availability directly from the collection cards instead.
        _shop.update({"listing_only": True, "reader_fallback": True})
    if _shop.get("id") == "pokegeodude":
        # The old deep category endpoint intermittently returns HTTP 500. The
        # storefront homepage exposes the current English 30th sealed products.
        _shop.update({
            "discovery": "/",
            "prospect_discoveries": [{"path": "/"}, {"path": "/sammelkarten/pokemon"}],
            "listing_only": True,
            "allow_empty": False,
            "assume_english": True,
            "reader_fallback": True,
        })
    if _shop.get("id") == "gamesisland":
        _shop["reader_fallback"] = True
    if _shop.get("id") == "tcglove":
        _shop.update({
            "discovery": "/pokemon/pokemon-vorbestellung/",
            "listing_only": True,
            "allow_empty": True,
            "reader_fallback": True,
        })
HEALTH_FILE = Path("monitor_health.json")


# ---------------------------------------------------------------------------
# Product identity / relevance guard.
# Keep the existing monitor relevance checks, but explicitly reject titles or
# URLs that identify a different TCG/franchise. This closes generic 30th
# Anniversary false positives such as Spider-Man anniversary booster packs.
# ---------------------------------------------------------------------------
_base_product_is_relevant = monitor.product_is_relevant


def _product_is_relevant_with_catalog_guard(title, page_text, shop, url=""):
    if not _base_product_is_relevant(title, page_text, shop, url):
        return False
    return product_catalog.candidate_allowed(title, url=url, page_text=page_text)


monitor.product_is_relevant = _product_is_relevant_with_catalog_guard


# Shopify products are frequently linked both as /products/<handle> and as
# /collections/<collection>/products/<handle>. They are the same listing.
# Preserve an optional locale prefix (/de/, /en/, ...), but remove the
# collection path so one shop cannot create multiple records for one product.
_base_canonical_product_url = engine._canonical_product_url


def _canonical_product_url(url):
    clean = _base_canonical_product_url(url)
    if not clean:
        return clean
    parts = urlsplit(clean)
    path = parts.path
    lower = path.lower()
    marker = "/products/"
    if marker in lower:
        marker_index = lower.index(marker)
        prefix = path[:marker_index]
        handle_path = path[marker_index:]
        # /de/collections/foo/products/x -> /de/products/x
        locale_match = re.match(r"^/([a-z]{2}(?:-[a-z]{2})?)/", prefix, re.I)
        locale_prefix = f"/{locale_match.group(1)}" if locale_match else ""
        path = locale_prefix + handle_path
    return urlunsplit((parts.scheme, parts.netloc, path, parts.query, ""))


engine._canonical_product_url = _canonical_product_url


# ---------------------------------------------------------------------------
# Detail-page health: allow_empty=True is valid when a shop genuinely has no
# matching 30th products. It must not hide the different case where matching
# product URLs were found but every product-page request failed.
# ---------------------------------------------------------------------------
_detail_lock = threading.Lock()
_detail_stats = {}
_shop_timings = {}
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
    started_at = time.monotonic()
    with _detail_lock:
        _detail_stats[shop_id] = {"attempts": 0, "failures": 0}

    result = _base_process_shop(shop, shop_old, known_product_urls=known_product_urls)

    # Every successful path (detail page, listing-only and catalog fallback)
    # passes through process_shop. Enrich here once so downstream alerts and
    # persisted status use the same canonical identity fields.
    enriched_products = {}
    rejected = []
    for url, product in (result.get("products") or {}).items():
        enriched = product_catalog.enrich_product(product)
        if enriched is None:
            rejected.append(product)
            continue
        canonical_url = _canonical_product_url(enriched.get("url") or url)
        if not canonical_url:
            continue
        enriched["url"] = canonical_url
        enriched_products[canonical_url] = enriched
    if rejected:
        for product in rejected:
            print(
                f"[{shop.get('name', shop_id)}] KATALOG-FILTER: "
                f"{product.get('title', product.get('url', 'unbekannt'))}"
            )
    result["products"] = enriched_products
    if isinstance(result.get("status"), dict) and result.get("successful"):
        result["status"]["product_count"] = len(enriched_products)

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

    if isinstance(result.get("status"), dict):
        if shop_id in WATCH_ONLY_SHOP_IDS and not result.get("successful"):
            result["status"]["watch_only"] = True
        else:
            result["status"].pop("watch_only", None)

    elapsed_ms = int((time.monotonic() - started_at) * 1000)
    with _detail_lock:
        _shop_timings[shop_id] = elapsed_ms
    print(f"[{shop.get('name', shop_id)}] LAUFZEIT: {elapsed_ms / 1000:.2f}s")
    return result


monitor.process_shop = _process_shop_with_health


# ---------------------------------------------------------------------------
# PREORDER alerts: existing transitions are handled by the base monitor; this
# adds the missing case where a completely new product first appears
# already orderable as PREORDER.
# ---------------------------------------------------------------------------
_base_main = monitor.main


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


def _enrich_status_file():
    status = monitor.load_status()

    # Hard cleanup: retired shops must leave no stale status or product records.
    shops = status.get("shops", {})
    if isinstance(shops, dict):
        status["shops"] = {
            shop_id: entry for shop_id, entry in shops.items()
            if shop_id not in RETIRED_SHOP_IDS
        }

    products = status.get("products", {})
    if isinstance(products, dict):
        normalized_products = {}
        for url, product in products.items():
            if not isinstance(product, dict) or product.get("shop_id") in RETIRED_SHOP_IDS:
                continue
            canonical_url = _canonical_product_url(product.get("url") or url)
            if not canonical_url:
                continue
            normalized = dict(product)
            normalized["url"] = canonical_url
            normalized_products[canonical_url] = normalized
        status["products"] = normalized_products

    enriched, rejected = product_catalog.enrich_status(status)
    monitor.save_status(enriched)
    meta = enriched.get("catalog_meta", {})
    print(
        "PRODUKT-KATALOG: "
        f"{meta.get('listings', 0)} Listings -> "
        f"{meta.get('canonical_products', 0)} kanonische Produkte"
    )
    for item in rejected:
        print(
            "KATALOG-FILTER ALT: "
            f"{item.get('shop_id', '?')} | {item.get('title', '')} | {item.get('url', '')}"
        )
    return enriched


def _write_health(mode, process_error=None):
    status = monitor.load_status()
    shop_status = status.get("shops", {})
    selected = list(monitor.SHOPS)

    successful = []
    failed = []
    watch = []
    for shop in selected:
        entry = shop_status.get(shop["id"], {})
        item = {
            "id": shop["id"],
            "name": shop["name"],
            "error": entry.get("last_error", "") if isinstance(entry, dict) else "",
        }
        if isinstance(entry, dict) and entry.get("ok") is True:
            successful.append(item)
        elif isinstance(entry, dict) and entry.get("watch_only") is True:
            watch.append(item)
        else:
            if not item["error"]:
                item["error"] = "kein erfolgreicher Status für diesen Lauf"
            failed.append(item)

    total = len(successful) + len(failed)
    ok_count = len(successful)
    ratio = (ok_count / total) if total else 1.0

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
        "watch_shops": len(watch),
        "tracked_shops": len(selected),
        "success_ratio": round(ratio, 4),
        "products": len(status.get("products", {})),
        "catalog_products": len(status.get("catalog", {})),
        "failed": failed,
        "process_error": str(process_error or ""),
        "shop_timings_ms": dict(sorted(_shop_timings.items(), key=lambda item: item[1], reverse=True)),
        "slowest_shops": [
            {"id": shop_id, "duration_ms": duration}
            for shop_id, duration in sorted(_shop_timings.items(), key=lambda item: item[1], reverse=True)[:20]
        ],
    }
    HEALTH_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"MONITOR-HEALTH: {health} | Modus={mode} | "
        f"Aktiv={ok_count}/{total} | Watch={len(watch)} | Listings={payload['products']} | "
        f"Katalog={payload['catalog_products']}"
    )


def main():
    mode = os.environ.get("MONITOR_MODE", "full").strip().lower()
    engine._apply_mode(mode)

    # Normalize first so URL cleanup cannot look like a new product. Then
    # migrate/filter the persisted state into the current catalog version before change
    # detection, so removing an old false positive cannot trigger alerts.
    _enrich_status_file()
    before = monitor.load_status().get("products", {})

    process_error = None
    try:
        _base_main()
        enriched = _enrich_status_file()
        after = enriched.get("products", {})
        _send_new_preorder_alerts(before, after)
    except Exception as exc:
        process_error = exc
        raise
    finally:
        _write_health(mode, process_error=process_error)


if __name__ == "__main__":
    main()
