import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import product_catalog


RETIRED_SHOP_IDS = {'tcgdistro', 'lootcave', 'pokegeodude', 'cardgameworld', 'cherrytcg', 'vedes', 'keepseven', 'duoshop', 'nettoonline', 'fantasywelt', 'kaufland', 'hawaiicards', 'pocketgames', 'pokestorm', 'farmersshop', 'pokeelite', 'traderonline', 'spielwarenkroemer', 'squarecard', 'mueller', 'evocards', 'galaxus', 'catchyourcards'}


def load(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def shop_stamp(entry):
    if not isinstance(entry, dict):
        return -1
    values = []
    for key in ("last_success", "last_failure"):
        try:
            values.append(int(entry.get(key, -1)))
        except (TypeError, ValueError):
            pass
    return max(values, default=-1)


def canonical_product_url(url):
    clean = str(url or "").split("?", 1)[0].split("#", 1)[0]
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
        locale_match = re.match(r"^/([a-z]{2}(?:-[a-z]{2})?)/", prefix, re.I)
        locale_prefix = f"/{locale_match.group(1)}" if locale_match else ""
        path = locale_prefix + handle_path
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def products_by_shop(status):
    grouped = {}
    unowned = {}
    for url, product in status.get("products", {}).items():
        if not isinstance(product, dict):
            continue
        canonical_url = canonical_product_url(product.get("url") or url)
        if not canonical_url:
            continue
        normalized = dict(product)
        normalized["url"] = canonical_url
        shop_id = normalized.get("shop_id")
        if shop_id:
            grouped.setdefault(shop_id, {})[canonical_url] = normalized
        else:
            unowned[canonical_url] = normalized
    return grouped, unowned


def merge(local, remote):
    local_shops = local.get("shops", {}) if isinstance(local.get("shops"), dict) else {}
    remote_shops = remote.get("shops", {}) if isinstance(remote.get("shops"), dict) else {}
    local_products, local_unowned = products_by_shop(local)
    remote_products, remote_unowned = products_by_shop(remote)

    merged_shops = {}
    merged_products = {}
    shop_ids = set(local_shops) | set(remote_shops) | set(local_products) | set(remote_products)

    for shop_id in sorted(shop_ids - RETIRED_SHOP_IDS):
        local_entry = local_shops.get(shop_id)
        remote_entry = remote_shops.get(shop_id)
        local_stamp = shop_stamp(local_entry)
        remote_stamp = shop_stamp(remote_entry)

        # Prefer the run with the later actual shop check. On an exact tie,
        # prefer origin/main so a stale queued run cannot undo a newer commit.
        use_local = local_entry is not None and (remote_entry is None or local_stamp > remote_stamp)
        source_shops = local_shops if use_local else remote_shops
        source_products = local_products if use_local else remote_products

        if shop_id in source_shops:
            merged_shops[shop_id] = source_shops[shop_id]
        elif shop_id in local_shops:
            merged_shops[shop_id] = local_shops[shop_id]
        elif shop_id in remote_shops:
            merged_shops[shop_id] = remote_shops[shop_id]

        for url, product in source_products.get(shop_id, {}).items():
            merged_products[url] = product

    # Legacy/unowned entries are rare. Preserve origin first and only add new
    # local entries rather than replacing an origin value without a shop clock.
    merged_products.update(local_unowned)
    merged_products.update(remote_unowned)

    versions = []
    for status in (local, remote):
        try:
            versions.append(int(status.get("version", 0)))
        except (TypeError, ValueError):
            pass

    merged = {
        "products": merged_products,
        "shops": merged_shops,
        "version": max(versions, default=3),
    }
    # Catalog data is derived, never merged. Rebuild it from the winning shop
    # snapshots so it cannot become stale after concurrent monitor runs.
    enriched, _ = product_catalog.enrich_status(merged)
    return enriched


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: merge_status.py LOCAL_RUN_STATUS REMOTE_STATUS")
    local_path, remote_path = sys.argv[1:]
    local = load(local_path)
    remote = load(remote_path)
    merged = merge(local, remote)
    Path(remote_path).write_text(
        json.dumps(merged, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(
        f"Status-Merge: {len(merged['shops'])} Shops, "
        f"{len(merged['products'])} Listings, "
        f"{len(merged.get('catalog', {}))} Katalogprodukte"
    )


if __name__ == "__main__":
    main()
