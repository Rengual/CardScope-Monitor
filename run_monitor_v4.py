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
):
    if shop["id"] not in existing:
        german_prospects.PROSPECTS.append(shop)
        german_prospects.PROSPECT_IDS.add(shop["id"])
        existing.add(shop["id"])

import run_monitor_v3


monitor = run_monitor_v3.monitor

# Some retailers expose known 30th product pages more reliably than their
# internal search. Keep discovery, but always add those concrete pages as seeds.
DIRECT_SEEDS = {}
for seed_map in (WAVE8_DIRECT_SEEDS, WAVE9_DIRECT_SEEDS):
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
