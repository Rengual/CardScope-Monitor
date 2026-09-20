import os

import run_monitor_v2
from german_prospects import install


monitor = run_monitor_v2.monitor
BLOCKED = set(run_monitor_v2.BLOCKED)
PROSPECT_IDS = install(monitor)


if __name__ == "__main__":
    mode = os.environ.get("MONITOR_MODE", "full").strip().lower()
    if mode == "main":
        monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop["id"] not in BLOCKED]
        prospect_count = sum(1 for shop in monitor.SHOPS if shop["id"] in PROSPECT_IDS)
        print(
            f"Monitor-Modus: stabil – {len(monitor.SHOPS)} Shops, "
            f"davon {prospect_count} deutsche Prospect-Shops; blockierte Shops übersprungen"
        )
    elif mode == "blocked":
        sentinel_id = "cardsrfun"
        monitor.SHOPS[:] = [
            shop for shop in monitor.SHOPS
            if shop["id"] in BLOCKED or shop["id"] == sentinel_id
        ]
        print("Monitor-Modus: degraded – 3 blockierte Shops + CardsRfun-Sentinel")
    else:
        prospect_count = sum(1 for shop in monitor.SHOPS if shop["id"] in PROSPECT_IDS)
        print(
            f"Monitor-Modus: vollständig – {len(monitor.SHOPS)} Shops, "
            f"davon {prospect_count} deutsche Prospect-Shops"
        )
    monitor.main()
