import os
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import german_prospects
from retail_prospects_registry import (
    ALL_PROSPECTS,
    DEGRADED_PROSPECT_IDS as REGISTRY_DEGRADED_IDS,
    DIRECT_SEEDS,
)


# Load every retailer batch through one registry. Duplicate IDs are already
# collapsed there, and adding a new wave no longer requires editing this file.
existing = {shop["id"] for shop in german_prospects.PROSPECTS}
for shop in ALL_PROSPECTS:
    if shop["id"] not in existing:
        german_prospects.PROSPECTS.append(shop)
        german_prospects.PROSPECT_IDS.add(shop["id"])
        existing.add(shop["id"])

import monitor_retail as run_monitor_v3


monitor = run_monitor_v3.monitor
ALL_CONFIGURED_SHOP_IDS = {shop["id"] for shop in monitor.SHOPS}


# ---------------------------------------------------------------------------
# Availability: an orderable preorder is actionable even when the same page
# also contains a future release date. Explicit sold-out wording still wins.
# ---------------------------------------------------------------------------
ORDER_ACTION_MARKERS = (
    "add to cart",
    "in den warenkorb",
    "in den warenkorb legen",
    "vorbestellen",
    "preorder now",
    "pre-order now",
    "pre-orders possible",
    "preorders possible",
    "vorbestellungen möglich",
)

_base_availability_from_text = monitor.availability_from_text


def _availability_with_orderable_preorders(text):
    lower = monitor.normalized_text(text).lower()
    has_false = any(marker in lower for marker in monitor.STOCK_FALSE)
    has_preorder = any(marker in lower for marker in monitor.PREORDER_MARKERS)
    has_order_action = any(marker in lower for marker in ORDER_ACTION_MARKERS)
    if has_preorder and has_order_action and not has_false:
        return "PREORDER"
    return _base_availability_from_text(text)


monitor.availability_from_text = _availability_with_orderable_preorders

_base_shopify_variant_state = monitor.shopify_variant_state


def _shopify_orderable_preorder_state(url, page_html, soup, shop):
    result = _base_shopify_variant_state(url, page_html, soup, shop)
    if not result:
        return result
    state, title, price = result
    detail_text = monitor.product_detail_text(soup)
    lower = monitor.normalized_text(f"{title} {detail_text}").lower()
    has_false = any(marker in lower for marker in monitor.STOCK_FALSE)
    has_preorder = any(marker in lower for marker in monitor.PREORDER_MARKERS)
    has_order_action = any(marker in lower for marker in ORDER_ACTION_MARKERS)
    if has_preorder and has_order_action and not has_false:
        state = "PREORDER"
    return state, title, price


monitor.shopify_variant_state = _shopify_orderable_preorder_state


# Listing-only pages used to let generic "coming soon" text beat an explicit
# sold-out marker. Re-evaluate the final card text conservatively.
_base_inspect_listing_product = monitor.inspect_listing_product


def _inspect_listing_product_safe(shop, url, link_title, card_text):
    product = _base_inspect_listing_product(shop, url, link_title, card_text)
    if not product:
        return product

    lower = monitor.normalized_text(card_text).lower()
    if any(marker in lower for marker in monitor.STOCK_FALSE):
        product["state"] = "OUT_OF_STOCK"
        product["available"] = False
        return product

    detail_state = monitor.availability_from_text(card_text)
    if detail_state in {"PREORDER", "LOW_STOCK", "IN_STOCK"}:
        product["state"] = detail_state
        product["available"] = detail_state in {"IN_STOCK", "LOW_STOCK"}
    elif detail_state == "COMING_SOON" and product.get("state") not in {
        "PREORDER",
        "LOW_STOCK",
        "IN_STOCK",
    }:
        product["state"] = "COMING_SOON"
        product["available"] = False
    return product


monitor.inspect_listing_product = _inspect_listing_product_safe


# ---------------------------------------------------------------------------
# URL hygiene. Shopify search links often point to the same product with
# _pos/_sid/_ss/variant query strings. Escaped JSON URLs from some storefronts
# (notably Card Game World) are not real links and are discarded.
# ---------------------------------------------------------------------------
TRACKING_QUERY_KEYS = {
    "_pos",
    "_sid",
    "_ss",
    "variant",
    "pr_prod_strat",
    "pr_rec_id",
    "pr_rec_pid",
    "pr_ref_pid",
    "pr_seq",
    "fbclid",
    "gclid",
}


def _canonical_product_url(url):
    raw = str(url or "").strip()
    if not raw or "\\" in raw or '"' in raw:
        return None

    parts = urlsplit(raw)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return None

    query = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        lower_key = key.lower()
        if lower_key in TRACKING_QUERY_KEYS or lower_key.startswith("utm_"):
            continue
        query.append((key, value))

    # Shopify product JSON contains all variants, so variant/search tracking
    # query strings add duplicate checks without adding useful stock coverage.
    if "/products/" in parts.path.lower():
        query = []

    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


_base_discover_product_links = monitor.discover_product_links


def _discover_clean(shop, known_product_urls=None):
    known = []
    for url in known_product_urls or []:
        clean = _canonical_product_url(url)
        if clean and not monitor.is_asset_url(clean) and clean not in known:
            known.append(clean)

    seed_urls = DIRECT_SEEDS.get(shop.get("id"), [])
    try:
        links = _base_discover_product_links(shop, known_product_urls=known)
    except Exception:
        if not seed_urls:
            raise
        links = {}

    for seed_url in seed_urls:
        links.setdefault(seed_url, "")

    cleaned = {}
    for url, title in links.items():
        clean = _canonical_product_url(url)
        if not clean or monitor.is_asset_url(clean):
            continue
        if clean not in cleaned or (not cleaned[clean] and title):
            cleaned[clean] = title
    return cleaned


monitor.discover_product_links = _discover_clean


# Normalize the persisted status once per run. This removes stale query-string
# duplicates and malformed escaped URLs before transition detection happens.
def _normalize_status_file():
    status = monitor.load_status()
    products = status.get("products", {})
    shops = status.get("shops", {})

    normalized = {}
    # Prefer an already-canonical record over a tracked duplicate.
    items = sorted(
        products.items(),
        key=lambda item: item[0] != (_canonical_product_url(item[0]) or item[0]),
    )
    for url, product in items:
        if product.get("shop_id") not in ALL_CONFIGURED_SHOP_IDS:
            continue
        clean = _canonical_product_url(url)
        if not clean or monitor.is_asset_url(clean):
            continue
        if clean in normalized:
            continue
        copy = dict(product)
        copy["url"] = clean
        normalized[clean] = copy

    clean_shops = {
        shop_id: data
        for shop_id, data in shops.items()
        if shop_id in ALL_CONFIGURED_SHOP_IDS
    }
    if normalized != products or clean_shops != shops:
        monitor.save_status({"products": normalized, "shops": clean_shops, "version": 4})


# PREORDER is intentionally separate from available=True, but opening a real
# preorder is still worth an ntfy alert. The legacy monitor already handles
# OUT/COMING/PREORDER -> IN_STOCK/LOW_STOCK restocks.
_base_main = monitor.main


def _main_with_preorder_alerts():
    _normalize_status_file()
    before = monitor.load_status().get("products", {})
    _base_main()
    after = monitor.load_status().get("products", {})

    for url, product in after.items():
        previous = before.get(url)
        if not previous:
            continue
        if previous.get("state") == "PREORDER" or product.get("state") != "PREORDER":
            continue
        try:
            monitor.send_ntfy(
                "🟣 30th Celebration Vorbestellung geöffnet",
                monitor.format_message(product, "VORBESTELLUNG JETZT MÖGLICH"),
                product.get("url") or url,
            )
            print("NTFY: Vorbestellung geöffnet", product.get("url") or url)
        except Exception as exc:
            print("NTFY-Fehler (Preorder):", exc)


monitor.main = _main_with_preorder_alerts


# ---------------------------------------------------------------------------
# Scheduling: fast sources every 5 minutes, blocked/slow sources every 30.
# ---------------------------------------------------------------------------
BLOCKED = set(run_monitor_v3.BLOCKED)
DEGRADED_PROSPECT_IDS = set(run_monitor_v3.DEGRADED_PROSPECT_IDS) | set(REGISTRY_DEGRADED_IDS)
PROSPECT_IDS = set(german_prospects.PROSPECT_IDS)


def _apply_mode(mode):
    if mode == "main":
        skipped = BLOCKED | DEGRADED_PROSPECT_IDS
        monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop["id"] not in skipped]
        label = "stabil"
    elif mode == "blocked":
        sentinel_id = "cardsrfun"
        retry_ids = BLOCKED | DEGRADED_PROSPECT_IDS | {sentinel_id}
        monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop["id"] in retry_ids]
        label = "degraded"
    else:
        label = "vollständig"

    prospect_count = sum(1 for shop in monitor.SHOPS if shop["id"] in PROSPECT_IDS)
    print(f"Monitor-Modus: {label} – {len(monitor.SHOPS)} Shops, davon {prospect_count} Prospect-Shops")


if __name__ == "__main__":
    _apply_mode(os.environ.get("MONITOR_MODE", "full").strip().lower())
    monitor.main()
