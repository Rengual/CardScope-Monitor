import os

import monitor_retail as retail


monitor = retail.monitor
BLOCKED = set(retail.BLOCKED)
DEGRADED_PROSPECT_IDS = set(retail.DEGRADED_PROSPECT_IDS)
PROSPECT_IDS = set(retail.PROSPECT_IDS)
ALL_CONFIGURED_SHOP_IDS = {shop["id"] for shop in monitor.SHOPS}


def _canonical_product_url(url):
    return retail.fallbacks.clean_url(url)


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
