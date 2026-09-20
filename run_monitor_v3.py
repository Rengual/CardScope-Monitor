import os

import german_prospects
import run_monitor_v2
from retail_prospects_extra import EXTRA_PROSPECTS


monitor = run_monitor_v2.monitor
BLOCKED = set(run_monitor_v2.BLOCKED)

existing_prospects = {shop["id"] for shop in german_prospects.PROSPECTS}
for shop in EXTRA_PROSPECTS:
    if shop["id"] not in existing_prospects:
        german_prospects.PROSPECTS.append(shop)
        german_prospects.PROSPECT_IDS.add(shop["id"])

PROSPECT_IDS = german_prospects.install(monitor)

# These prospects were blocked by the GitHub runner in the first verification.
# New chain prospects start here too and move to the fast pool after a clean test.
DEGRADED_PROSPECT_IDS = {
    "traderonline",
    "farmersshop",
    "vedes",
    "pokeice",
    "rossmann",
    "mueller",
    "hugendubel",
}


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
