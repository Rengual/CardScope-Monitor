from __future__ import annotations

import pprint
import re
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def write(path: str, text: str) -> None:
    (ROOT / path).write_text(text, encoding="utf-8")


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected exactly one match, got {count}")
    return text.replace(old, new, 1)


def source_key(path: Path):
    if path.name == "retail_prospects_extra.py":
        return (0, 0)
    if path.name == "retail_prospects_more.py":
        return (1, 0)
    match = re.fullmatch(r"retail_prospects_wave(\d+)\.py", path.name)
    return (2, int(match.group(1))) if match else (99, 0)


# Consolidate the fragmented prospect wave files into one data-only catalog.
sources = sorted(
    [p for p in ROOT.glob("retail_prospects_*.py") if p.name != "retailer_catalog.py"],
    key=source_key,
)
by_id: dict[str, dict] = {}
direct_seeds: dict[str, list[str]] = {}
for source in sources:
    namespace = runpy.run_path(str(source))
    for name, value in namespace.items():
        if name.endswith("_PROSPECTS") and isinstance(value, list):
            for shop in value:
                if isinstance(shop, dict) and shop.get("id"):
                    by_id[shop["id"]] = dict(shop)
        elif name.endswith("_DIRECT_SEEDS") and isinstance(value, dict):
            for shop_id, urls in value.items():
                bucket = direct_seeds.setdefault(shop_id, [])
                for url in urls:
                    if url not in bucket:
                        bucket.append(url)

catalog = (
    '"""Consolidated retailer definitions for the Pokémon 30th monitor.\n\n'
    "This is data only. Runtime/discovery logic lives in the monitor modules.\n"
    '"""\n\n'
    "ALL_PROSPECTS = "
    + pprint.pformat(list(by_id.values()), width=120, sort_dicts=False)
    + "\n\nDIRECT_SEEDS = "
    + pprint.pformat(direct_seeds, width=120, sort_dicts=False)
    + "\n"
)
write("retailer_catalog.py", catalog)
print(f"Consolidated {len(by_id)} retailer definitions from {len(sources)} files")

# Feed every consolidated retailer through the same prospect installer so all
# shops get the same reachability semantics, discovery handling and defaults.
retail = read("monitor_retail.py")
retail = replace_once(retail, "import monitor_fallbacks as run_monitor_v2\nfrom retail_prospects_extra import EXTRA_PROSPECTS\n", "import monitor_fallbacks as fallbacks\nfrom retailer_catalog import ALL_PROSPECTS, DIRECT_SEEDS\n", "monitor_retail imports")
retail = retail.replace("run_monitor_v2.", "fallbacks.")
old_setup = '''existing_prospects = {shop["id"] for shop in german_prospects.PROSPECTS}\nfor shop in EXTRA_PROSPECTS:\n    if shop["id"] not in existing_prospects:\n        german_prospects.PROSPECTS.append(shop)\n        german_prospects.PROSPECT_IDS.add(shop["id"])\n\nPROSPECT_IDS = german_prospects.install(monitor)\n'''
new_setup = '''# Merge the historical German list with the single consolidated retailer catalog.\n# Later catalog definitions intentionally override older definitions with the same ID.\nprospects_by_id = {shop["id"]: dict(shop) for shop in german_prospects.PROSPECTS}\nfor catalog_shop in ALL_PROSPECTS:\n    shop = dict(catalog_shop)\n    seeds = DIRECT_SEEDS.get(shop["id"], [])\n    if seeds:\n        shop["direct_seeds"] = list(seeds)\n    prospects_by_id[shop["id"]] = shop\n\ngerman_prospects.PROSPECTS[:] = list(prospects_by_id.values())\ngerman_prospects.PROSPECT_IDS.clear()\ngerman_prospects.PROSPECT_IDS.update(prospects_by_id)\nPROSPECT_IDS = german_prospects.install(monitor)\n'''
retail = replace_once(retail, old_setup, new_setup, "monitor_retail catalog setup")
write("monitor_retail.py", retail)

# Slim runtime: no dynamic module discovery and no old version-number aliases.
runtime = '''import os\n\nimport monitor_retail as retail\n\n\nmonitor = retail.monitor\nBLOCKED = set(retail.BLOCKED)\nDEGRADED_PROSPECT_IDS = set(retail.DEGRADED_PROSPECT_IDS)\nPROSPECT_IDS = set(retail.PROSPECT_IDS)\nALL_CONFIGURED_SHOP_IDS = {shop["id"] for shop in monitor.SHOPS}\n\n\ndef _canonical_product_url(url):\n    return retail.fallbacks.clean_url(url)\n\n\ndef _apply_mode(mode):\n    if mode == "main":\n        skipped = BLOCKED | DEGRADED_PROSPECT_IDS\n        monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop["id"] not in skipped]\n        label = "stabil"\n    elif mode == "blocked":\n        sentinel_id = "cardsrfun"\n        retry_ids = BLOCKED | DEGRADED_PROSPECT_IDS | {sentinel_id}\n        monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop["id"] in retry_ids]\n        label = "degraded"\n    else:\n        label = "vollständig"\n\n    prospect_count = sum(1 for shop in monitor.SHOPS if shop["id"] in PROSPECT_IDS)\n    print(f"Monitor-Modus: {label} – {len(monitor.SHOPS)} Shops, davon {prospect_count} Prospect-Shops")\n\n\nif __name__ == "__main__":\n    _apply_mode(os.environ.get("MONITOR_MODE", "full").strip().lower())\n    monitor.main()\n'''
write("monitor_runtime.py", runtime)

# Give the module chain functional names internally as well.
fallbacks = read("monitor_fallbacks.py")
fallbacks = replace_once(fallbacks, "import monitor_discovery as run_monitor\n", "import monitor_discovery as discovery\n", "monitor_fallbacks import")
fallbacks = fallbacks.replace("run_monitor.", "discovery.")
write("monitor_fallbacks.py", fallbacks)

public = read("monitor.py")
public = public.replace("import monitor_runtime as run_monitor_v4", "import monitor_runtime as runtime")
public = public.replace("run_monitor_v4.", "runtime.")
public = public.replace("_base_v4_main", "_base_main")
public = public.replace("_canonical_product_url_v5", "_canonical_product_url")
public = public.replace("# PREORDER alerts: V4 already alerts when an existing product transitions to\n# PREORDER. V5 adds the missing case: a completely new product first appears\n", "# PREORDER alerts: existing transitions are handled by the base monitor; this\n# adds the missing case where a completely new product first appears\n")
public = public.replace("catalog version 5", "the current catalog version")
write("monitor.py", public)

# Prospect discovery only needs the product families the user actually monitors.
german = read("german_prospects.py")
target_re = '''TARGET_RE = re.compile(\n    r"(?:ultra[-\\s]*premium|\\bupc\\b|elite[-\\s]*trainer[-\\s]*box|\\betb\\b|top[-\\s]*trainer[-\\s]*box|pokemon[-\\s]*center.*trainer[-\\s]*box)",\n    re.I,\n)\n'''
if "TARGET_RE = re.compile(" not in german:
    german = replace_once(german, "SINGLE_RE = re.compile(\n", target_re + "SINGLE_RE = re.compile(\n", "german target regex")
german = replace_once(
    german,
    '''                if not ANNIVERSARY_RE.search(context):\n                    continue\n                candidate = _clean(urljoin(url, href))\n''',
    '''                if not ANNIVERSARY_RE.search(context):\n                    continue\n                if not TARGET_RE.search(context):\n                    continue\n                candidate = _clean(urljoin(url, href))\n''',
    "prospect candidate target filter",
)
german = replace_once(
    german,
    '''                if not ANNIVERSARY_RE.search(href):\n                    continue\n                candidate = _clean(urljoin(url, href))\n''',
    '''                if not ANNIVERSARY_RE.search(href) or not TARGET_RE.search(href):\n                    continue\n                candidate = _clean(urljoin(url, href))\n''',
    "prospect canonical target filter",
)
known_block = '''        for known_url in known_product_urls:\n            if _same_host(known_url, shop["base"]):\n                links.setdefault(_clean(known_url), "")\n\n        reachable = False\n'''
seed_block = '''        for known_url in known_product_urls:\n            if _same_host(known_url, shop["base"]):\n                links.setdefault(_clean(known_url), "")\n\n        # Direct seeds are retained from the old wave data but live on the shop\n        # definition now, so there is no separate registry or seed module.\n        for seed in shop.get("direct_seeds", []):\n            candidate = _clean(urljoin(shop["base"], seed))\n            if _same_host(candidate, shop["base"]) and ANNIVERSARY_RE.search(candidate) and TARGET_RE.search(candidate):\n                links.setdefault(candidate, "")\n\n        reachable = False\n'''
german = replace_once(german, known_block, seed_block, "prospect direct seeds")
write("german_prospects.py", german)

# A clear product title wins over a misleading URL/category slug. This prevents
# e.g. a First Partner Card Set from being classified as an ETB only because a
# retailer placed it below a top-trainer-box URL.
catalog_py = read("product_catalog.py")
old_classifier = '''def classify_official_product(title, url=""):\n    context = _match_text(f"{title} {url}")\n    for item in OFFICIAL_PRODUCTS:\n        if any(re.search(pattern, context, re.I) for pattern in item["patterns"]):\n            return item\n    return None\n'''
new_classifier = '''def classify_official_product(title, url=""):\n    title_context = _match_text(title)\n    for item in OFFICIAL_PRODUCTS:\n        if any(re.search(pattern, title_context, re.I) for pattern in item["patterns"]):\n            return item\n\n    # If the title explicitly names a different sealed 30th product family, do\n    # not allow an unrelated category word in the URL to turn it into ETB/UPC.\n    explicit_other = re.search(\n        r"\\b(?:first partner|booster(?: bundle)?|mini tin|tech sticker|battle deck|figure collection|ex box|binder|poster|blister)\\b",\n        title_context,\n        re.I,\n    )\n    if explicit_other:\n        return None\n\n    context = _match_text(f"{title} {url}")\n    for item in OFFICIAL_PRODUCTS:\n        if any(re.search(pattern, context, re.I) for pattern in item["patterns"]):\n            return item\n    return None\n'''
catalog_py = replace_once(catalog_py, old_classifier, new_classifier, "catalog title precedence")
write("product_catalog.py", catalog_py)

# Preserve the freshly generated health file before the status merge performs a
# git reset; otherwise the workflow reports/commits the previous run's health.
workflow = read(".github/workflows/cardsrfun.yml")
workflow = replace_once(
    workflow,
    '''          cp status.json /tmp/monitor-run-status.json\n          git config user.name "Pokémon 30th Monitor"\n''',
    '''          cp status.json /tmp/monitor-run-status.json\n          if [[ -f monitor_health.json ]]; then\n            cp monitor_health.json /tmp/monitor-health.json\n          fi\n          git config user.name "Pokémon 30th Monitor"\n''',
    "workflow preserve health",
)
workflow = replace_once(
    workflow,
    '''          if [[ ! -f monitor_health.json ]]; then\n            echo "monitor_health.json fehlt; nichts zu speichern."\n            exit 0\n          fi\n          cp monitor_health.json /tmp/monitor-health.json\n''',
    '''          if [[ -f /tmp/monitor-health.json ]]; then\n            cp /tmp/monitor-health.json monitor_health.json\n          elif [[ ! -f monitor_health.json ]]; then\n            echo "monitor_health.json fehlt; nichts zu speichern."\n            exit 0\n          else\n            cp monitor_health.json /tmp/monitor-health.json\n          fi\n''',
    "workflow restore health",
)
write(".github/workflows/cardsrfun.yml", workflow)

# Remove the fragmented source data and obsolete one-time patch machinery.
for path in sources:
    path.unlink()
for obsolete in [
    ROOT / "patch_problem_shop_phase2.py",
    ROOT / ".github/workflows/patch-problem-shop-phase2.yml",
]:
    if obsolete.exists():
        obsolete.unlink()

print("Refactor complete")
