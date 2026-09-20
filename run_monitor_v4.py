import os

import german_prospects
from retail_prospects_more import MORE_PROSPECTS
from retail_prospects_wave3 import WAVE3_PROSPECTS
from retail_prospects_wave4 import WAVE4_PROSPECTS
from retail_prospects_wave5 import WAVE5_PROSPECTS
from retail_prospects_wave6 import WAVE6_PROSPECTS
from retail_prospects_wave7 import WAVE7_PROSPECTS
from retail_prospects_wave8 import WAVE8_PROSPECTS, WAVE8_DIRECT_SEEDS
from retail_prospects_wave9 import WAVE9_PROSPECTS, WAVE9_DIRECT_SEEDS
from retail_prospects_wave10 import WAVE10_PROSPECTS, WAVE10_DIRECT_SEEDS
from retail_prospects_wave11 import WAVE11_PROSPECTS, WAVE11_DIRECT_SEEDS
from retail_prospects_wave12 import WAVE12_PROSPECTS, WAVE12_DIRECT_SEEDS
from retail_prospects_wave13 import WAVE13_PROSPECTS, WAVE13_DIRECT_SEEDS
from retail_prospects_wave14 import WAVE14_PROSPECTS, WAVE14_DIRECT_SEEDS
from retail_prospects_wave15 import WAVE15_PROSPECTS, WAVE15_DIRECT_SEEDS
from retail_prospects_wave16 import WAVE16_PROSPECTS, WAVE16_DIRECT_SEEDS
from retail_prospects_wave17 import WAVE17_PROSPECTS, WAVE17_DIRECT_SEEDS
from retail_prospects_wave18 import WAVE18_PROSPECTS, WAVE18_DIRECT_SEEDS
from retail_prospects_wave19 import WAVE19_PROSPECTS, WAVE19_DIRECT_SEEDS


# Add all expansion batches before v3 installs the shared prospect hooks.
existing = {shop["id"] for shop in german_prospects.PROSPECTS}
for shop in (
    MORE_PROSPECTS
    + WAVE3_PROSPECTS
    + WAVE4_PROSPECTS
    + WAVE5_PROSPECTS
    + WAVE6_PROSPECTS
    + WAVE7_PROSPECTS
    + WAVE8_PROSPECTS
    + WAVE9_PROSPECTS
    + WAVE10_PROSPECTS
    + WAVE11_PROSPECTS
    + WAVE12_PROSPECTS
    + WAVE13_PROSPECTS
    + WAVE14_PROSPECTS
    + WAVE15_PROSPECTS
    + WAVE16_PROSPECTS
    + WAVE17_PROSPECTS
    + WAVE18_PROSPECTS
    + WAVE19_PROSPECTS
):
    if shop["id"] not in existing:
        german_prospects.PROSPECTS.append(shop)
        german_prospects.PROSPECT_IDS.add(shop["id"])
        existing.add(shop["id"])

import run_monitor_v3


monitor = run_monitor_v3.monitor

# A purchasable preorder must not be hidden by generic "coming soon" / future
# release text. Explicit sold-out wording still wins. This fixes stores such as
# FantasiaCards and Geo.Store where ordering is open before the ship date.
_base_availability_from_text = monitor.availability_from_text


def _availability_with_orderable_preorders(text):
    lower = monitor.normalized_text(text).lower()
    has_false = any(marker in lower for marker in monitor.STOCK_FALSE)
    has_preorder = any(marker in lower for marker in monitor.PREORDER_MARKERS)
    has_order_action = any(marker in lower for marker in (
        "add to cart",
        "in den warenkorb",
        "in den warenkorb legen",
        "vorbestellen",
        "preorder now",
        "pre-order now",
        "pre-orders possible",
        "preorders possible",
        "vorbestellungen möglich",
    ))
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
    has_order_action = any(marker in lower for marker in (
        "add to cart",
        "in den warenkorb",
        "in den warenkorb legen",
        "vorbestellen",
        "preorder now",
        "pre-order now",
    ))
    if has_preorder and has_order_action and not has_false:
        state = "PREORDER"
    return state, title, price


monitor.shopify_variant_state = _shopify_orderable_preorder_state

# Some retailers expose known 30th product pages more reliably than their
# internal search. Keep discovery, but always add those concrete pages as seeds.
DIRECT_SEEDS = {}
for seed_map in (
    WAVE8_DIRECT_SEEDS,
    WAVE9_DIRECT_SEEDS,
    WAVE10_DIRECT_SEEDS,
    WAVE11_DIRECT_SEEDS,
    WAVE12_DIRECT_SEEDS,
    WAVE13_DIRECT_SEEDS,
    WAVE14_DIRECT_SEEDS,
    WAVE15_DIRECT_SEEDS,
    WAVE16_DIRECT_SEEDS,
    WAVE17_DIRECT_SEEDS,
    WAVE18_DIRECT_SEEDS,
    WAVE19_DIRECT_SEEDS,
):
    for shop_id, urls in seed_map.items():
        DIRECT_SEEDS.setdefault(shop_id, []).extend(urls)

_base_discover_product_links = monitor.discover_product_links


def _discover_with_direct_seeds(shop, known_product_urls=None):
    seed_urls = DIRECT_SEEDS.get(shop.get("id"), [])
    try:
        links = _base_discover_product_links(shop, known_product_urls=known_product_urls)
    except Exception:
        if not seed_urls:
            raise
        links = {}
    for seed_url in seed_urls:
        links.setdefault(seed_url, "")
    return links


monitor.discover_product_links = _discover_with_direct_seeds

BLOCKED = set(run_monitor_v3.BLOCKED)
DEGRADED_PROSPECT_IDS = set(run_monitor_v3.DEGRADED_PROSPECT_IDS)
# Keep blocked/transient/slow sources out of the five-minute path and retry
# them on the 30-minute degraded cadence.
DEGRADED_PROSPECT_IDS.update({"pokeice", "mueller", "evocards", "hawaiicards", "tcglove", "duoshop"})
PROSPECT_IDS = set(german_prospects.PROSPECT_IDS)


if __name__ == "__main__":
    mode = os.environ.get("MONITOR_MODE", "full").strip().lower()
    if mode == "main":
        skipped = BLOCKED | DEGRADED_PROSPECT_IDS
        monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop["id"] not in skipped]
        prospect_count = sum(1 for shop in monitor.SHOPS if shop["id"] in PROSPECT_IDS)
        print(
            f"Monitor-Modus: stabil – {len(monitor.SHOPS)} Shops, "
            f"davon {prospect_count} deutsche Prospect-Shops; degraded Shops übersprungen"
        )
    elif mode == "blocked":
        sentinel_id = "cardsrfun"
        retry_ids = BLOCKED | DEGRADED_PROSPECT_IDS | {sentinel_id}
        monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop["id"] in retry_ids]
        print(
            f"Monitor-Modus: degraded – {len(monitor.SHOPS) - 1} Retry-Shops "
            f"+ CardsRfun-Sentinel"
        )
    else:
        prospect_count = sum(1 for shop in monitor.SHOPS if shop["id"] in PROSPECT_IDS)
        print(
            f"Monitor-Modus: vollständig – {len(monitor.SHOPS)} Shops, "
            f"davon {prospect_count} deutsche Prospect-Shops"
        )
    monitor.main()
