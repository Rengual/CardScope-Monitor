"""Central loader for retailer prospect batches.

The individual wave files are intentionally kept as small data-only modules so
new shops can be added without touching monitor logic. This registry discovers
all wave modules automatically, merges duplicate shop IDs, deduplicates direct
seed URLs, and owns the slow/degraded retry list.
"""

from __future__ import annotations

import importlib
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent

# These two predate the numbered waves and remain valid data sources.
STATIC_MODULES = ["retail_prospects_extra", "retail_prospects_more"]


def _wave_number(path: Path) -> int:
    match = re.search(r"wave(\d+)$", path.stem)
    return int(match.group(1)) if match else 10_000


def _module_names() -> list[str]:
    wave_modules = [path.stem for path in sorted(ROOT.glob("retail_prospects_wave*.py"), key=_wave_number)]
    return STATIC_MODULES + wave_modules


def _extract(module):
    prospects = []
    seeds = {}
    for name, value in vars(module).items():
        if name.endswith("_PROSPECTS") and isinstance(value, list):
            prospects.extend(value)
        elif name.endswith("_DIRECT_SEEDS") and isinstance(value, dict):
            for shop_id, urls in value.items():
                seeds.setdefault(shop_id, []).extend(urls)
    return prospects, seeds


def load_registry():
    by_id = {}
    seeds = {}

    for module_name in _module_names():
        module = importlib.import_module(module_name)
        module_prospects, module_seeds = _extract(module)

        for shop in module_prospects:
            shop_id = shop.get("id")
            if not shop_id:
                continue
            # Later waves may intentionally refine an older shop definition.
            by_id[shop_id] = dict(shop)

        for shop_id, urls in module_seeds.items():
            bucket = seeds.setdefault(shop_id, [])
            for url in urls:
                if url not in bucket:
                    bucket.append(url)

    return list(by_id.values()), seeds


ALL_PROSPECTS, DIRECT_SEEDS = load_registry()

# Sources that are useful enough to keep, but repeatedly block/timeout GitHub
# runners or have product pages that are not reliable enough for the 5-minute
# path. They are retried by the 30-minute degraded workflow instead.
DEGRADED_PROSPECT_IDS = {
    "pokeice",
    "mueller",
    "evocards",
    "hawaiicards",
    "tcglove",
    "duoshop",
    "cherrytcg",
    "nettoonline",
    "kaufland",
    "galaxus",
    "keepseven",
    "fantasywelt",
    "spielwarenkroemer",
    "cardtree",
    "cardgameworld",
    "lootcave",
    "starzcollectibles",
}
