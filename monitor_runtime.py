import os

import importlib
import re
from pathlib import Path

import german_prospects
import monitor_retail as run_monitor_v3


monitor = run_monitor_v3.monitor
BLOCKED = set(run_monitor_v3.BLOCKED)
DEGRADED_PROSPECT_IDS = set(run_monitor_v3.DEGRADED_PROSPECT_IDS)
def _load_all_prospects():
    modules = ["retail_prospects_more"]
    root = Path(__file__).resolve().parent
    waves = sorted(
        root.glob("retail_prospects_wave*.py"),
        key=lambda path: int(re.search(r"wave(\\d+)$", path.stem).group(1)),
    )
    modules.extend(path.stem for path in waves)

    by_id = {shop["id"]: dict(shop) for shop in monitor.SHOPS}
    for module_name in modules:
        module = importlib.import_module(module_name)
        for name, value in vars(module).items():
            if not name.endswith("_PROSPECTS") or not isinstance(value, list):
                continue
            for shop in value:
                if shop.get("id"):
                    by_id[shop["id"]] = dict(shop)
    return list(by_id.values())


monitor.SHOPS[:] = _load_all_prospects()
PROSPECT_IDS = {shop["id"] for shop in monitor.SHOPS}
ALL_CONFIGURED_SHOP_IDS = set(PROSPECT_IDS)


def _canonical_product_url(url):
    return run_monitor_v3.run_monitor_v2.clean_url(url)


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
