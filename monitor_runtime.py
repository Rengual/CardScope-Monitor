import os
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import german_prospects
from retail_prospects_registry import (
    ALL_PROSPECTS,
    DEGRADED_PROSPECT_IDS as REGISTRY_DEGRADED_IDS,
    DIRECT_SEEDS,
)


# Load every retailer batch through one registry. Duplicate IDs are already
DEGRADED_PROSPECT_IDS = set(run_monitor_v3.DEGRADED_PROSPECT_IDS)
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
