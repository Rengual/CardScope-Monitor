from __future__ import annotations

import ast
import json
import os
import pprint
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "monitor_engine.py"
RUNNER = ROOT / "monitor.py"
RETAILERS = ROOT / "retailer_catalog.py"
TESTS = ROOT / "test_monitor_structure.py"
TEST_WORKFLOW = ROOT / ".github/workflows/catalog-tests.yml"
README = ROOT / "README.md"

RETIRED = {
    "spielwarenkroemer", "traderonline", "farmersshop", "vedes", "evocards",
    "hawaiicards", "duoshop", "keepseven", "fantasywelt", "catchyourcards",
    "cherrytcg", "galaxus", "kaufland", "lootcave", "nettoonline",
    "pocketgames", "pokeelite", "pokegeodude", "pokestorm", "tcgdistro",
    "mueller", "cardgameworld",
}

# These nine active prospects still lived only in the historical embedded
# prospect list. Move them into retailer_catalog before deleting that list.
MIGRATED_PROSPECTS = [
    {
        "id": "cardbuddys",
        "name": "CardBuddys",
        "base": "https://cardbuddys.de",
        "discovery": "/search?q=30th&type=product",
        "prospect_discoveries": [
            {"path": "/search?q=30th&type=product"},
            {"path": "/collections/pokemon"},
            {"path": "/collections/pokemon-boxen"},
            {"path": "/collections/pokemon-displays-booster"},
        ],
    },
    {
        "id": "pokeherze",
        "name": "PokeHerze",
        "base": "https://pokeherze.de",
        "discovery": "/collections/pokemon-englisch",
        "prospect_discoveries": [
            {"path": "/collections/pokemon-englisch", "english": True},
            {"path": "/collections/booster-englisch", "english": True},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "cardcosmos",
        "name": "cardcosmos",
        "base": "https://cardcosmos.de",
        "discovery": "/collections/pokemon-karten-englisch",
        "prospect_discoveries": [
            {"path": "/collections/pokemon-karten-englisch", "english": True},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "eternalgame",
        "name": "EternalGame",
        "base": "https://eternalgame.de",
        "discovery": "/collections/pokemon-collections-englisch",
        "prospect_discoveries": [
            {"path": "/collections/pokemon-collections-englisch", "english": True},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "magicfeel",
        "name": "Magic Feel",
        "base": "https://www.magic-feel.de",
        "discovery": "/pokemon/",
        "prospect_discoveries": [
            {"path": "/pokemon/"},
            {"path": "/search?sSearch=30th"},
        ],
    },
    {
        "id": "gatetothegames",
        "name": "Gate to the Games",
        "base": "https://www.gate-to-the-games.de",
        "discovery": "/Pokemon-Karten/Pokemon-Sammelkarten/",
        "prospect_discoveries": [
            {"path": "/Pokemon-Karten/Pokemon-Sammelkarten/"},
            {"path": "/Pokemon-Karten/Pokemon-Displays/"},
            {"path": "/Pokemon-Karten/Pokemon-Booster/"},
            {"path": "/Pokemon-Karten/Sonderboxen/"},
            {"path": "/Pokemon-Karten/Pokemon-Tin-Boxen/"},
        ],
    },
    {
        "id": "pokeice",
        "name": "PokeIce",
        "base": "https://pokeice.com",
        "discovery": "/shop-pokemon/",
        "prospect_discoveries": [
            {"path": "/shop-pokemon/"},
            {"path": "/?s=30th&post_type=product"},
        ],
    },
    {
        "id": "smythstoys",
        "name": "Smyths Toys",
        "base": "https://www.smythstoys.com",
        "discovery": "/de/de-de/spielzeug/action-spielzeug/pokemon/pokemon-karten/c/SM1001012002",
        "prospect_discoveries": [
            {"path": "/de/de-de/spielzeug/action-spielzeug/pokemon/pokemon-karten/c/SM1001012002"},
        ],
    },
    {
        "id": "lotticards",
        "name": "LottiCards",
        "base": "https://www.lotticards.de",
        "discovery": "/pokemon-sammelkarten",
        "prospect_discoveries": [
            {"path": "/pokemon-sammelkarten"},
            {"path": "/Bestseller__englische-karten", "english": True},
            {"path": "/?qs=30th"},
        ],
    },
]


def active_ids() -> list[str]:
    env = os.environ.copy()
    env.setdefault("NTFY_TOPIC", "structure-test")
    code = r'''
import json
import monitor
print("__ACTIVE_IDS__=" + json.dumps(sorted(shop["id"] for shop in monitor.monitor.SHOPS)))
'''
    out = subprocess.check_output(["python", "-c", code], cwd=ROOT, env=env, text=True)
    marker = "__ACTIVE_IDS__="
    line = next((line for line in out.splitlines() if line.startswith(marker)), None)
    if not line:
        raise RuntimeError(f"active shop marker missing: {out[-2000:]}")
    return json.loads(line[len(marker):])


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected exactly one match, got {count}")
    return text.replace(old, new, 1)


before_ids = active_ids()
if len(before_ids) != 149 or len(before_ids) != len(set(before_ids)):
    raise RuntimeError(f"unexpected active shop baseline: {len(before_ids)} / {len(set(before_ids))}")

engine = ENGINE.read_text(encoding="utf-8")
runner = RUNNER.read_text(encoding="utf-8")
retailers = RETAILERS.read_text(encoding="utf-8")
workflow = TEST_WORKFLOW.read_text(encoding="utf-8")
readme = README.read_text(encoding="utf-8")

# Move core shop data out of monitor_engine.py.
shops_start = engine.index("SHOPS = [")
shops_end = engine.index("\n\nENGLISH_MARKERS =", shops_start)
core_shops = ast.literal_eval(engine[shops_start + len("SHOPS = "):shops_end])
core_shops = [shop for shop in core_shops if shop.get("id") not in RETIRED]
if not core_shops or len(core_shops) != len({shop["id"] for shop in core_shops}):
    raise RuntimeError("invalid core shop extraction")
core_text = pprint.pformat(core_shops, width=140, sort_dicts=False)
engine = engine[:shops_start] + "from retailer_catalog import CORE_SHOPS\n\nSHOPS = [dict(shop) for shop in CORE_SHOPS]" + engine[shops_end:]

# Make imports/test tooling independent from notification secrets.
engine = replace_once(
    engine,
    'NTFY_TOPIC = os.environ["NTFY_TOPIC"]\nNTFY_URL = f"https://ntfy.sh/{NTFY_TOPIC}"',
    'NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()\nNTFY_URL = f"https://ntfy.sh/{NTFY_TOPIC}" if NTFY_TOPIC else ""',
    "optional ntfy import",
)
notify_pattern = re.compile(r'(^def send_ntfy\(title, message, click_url=None, priority="urgent"\):\n)', re.M)
engine, count = notify_pattern.subn(
    r'\1    if not NTFY_TOPIC:\n        raise RuntimeError("NTFY_TOPIC is required to send notifications")\n',
    engine,
    count=1,
)
if count != 1:
    raise RuntimeError("top-level send_ntfy not found")

# Delete the historical embedded prospect registry; generic prospect behavior stays.
prospect_layer = engine.index("def _install_prospects_layer():")
prospects_start = engine.index("    PROSPECTS = [", prospect_layer)
prospects_end = engine.index("\n\n    PROSPECT_IDS =", prospects_start)
engine = engine[:prospects_start] + "    PROSPECTS = []" + engine[prospects_end:]

# retailer_catalog is now the only source fed into the generic prospect installer.
merge_start = engine.index("    # Merge the historical German list with the single consolidated retailer catalog.")
merge_end = engine.index("\n\n    # Confirmed GitHub-runner problem shops.", merge_start)
engine = engine[:merge_start] + '''    # retailer_catalog.py is the single source of retailer data.
    prospects = []
    for catalog_shop in ALL_PROSPECTS:
        shop = dict(catalog_shop)
        seeds = DIRECT_SEEDS.get(shop["id"], [])
        if seeds:
            shop["direct_seeds"] = list(seeds)
        prospects.append(shop)

    german_prospects.PROSPECTS[:] = prospects
    german_prospects.PROSPECT_IDS.clear()
    german_prospects.PROSPECT_IDS.update(shop["id"] for shop in prospects)
    PROSPECT_IDS = german_prospects.install(monitor)''' + engine[merge_end:]

deg_start = engine.index("    DEGRADED_PROSPECT_IDS = {", merge_start)
deg_end = engine.index("\n    }", deg_start) + len("\n    }")
engine = engine[:deg_start] + '    DEGRADED_PROSPECT_IDS = {"pokeice"}' + engine[deg_end:]

# Remove the second dead fallback stack for retired tcgdistro/pocketgames/catchyourcards.
fallback_layer = engine.index("def _install_fallbacks_layer():")
vars_start = engine.index("    PREDICTIVE_PRODUCTS = {}", fallback_layer)
log_context = engine.index("    LOG_CONTEXT = threading.local()", vars_start)
engine = engine[:vars_start] + "    BLOCKED = set()\n" + engine[log_context:]
functions_start = engine.index("    def add_predictive_products", fallback_layer)
process_start = engine.index("    def process_shop(", functions_start)
engine = engine[:functions_start] + '''    def discover(shop, known_product_urls=None):
        links = BASE_DISCOVER(shop, known_product_urls=known_product_urls)
        if not links and shop.get("allow_empty"):
            reachable, detail = verify_allow_empty_reachable(shop)
            if not reachable:
                raise RuntimeError(f"allow_empty verworfen: kein Discovery-Endpunkt erreichbar ({detail})")
            print(f"Leere Discovery verifiziert erreichbar: {detail}")
        return links


    def inspect(shop, url, link_title):
        return BASE_INSPECT(shop, url, link_title)


''' + engine[process_start:]

# retailer_catalog.py owns retirements, core shops and all prospect data.
if "CORE_SHOPS =" in retailers or "RETIRED_SHOP_IDS =" in retailers:
    raise RuntimeError("retailer catalog already contains cleanup markers")
insert_at = retailers.index("\n\nALL_PROSPECTS =")
retired_text = pprint.pformat(frozenset(RETIRED), width=120)
retailers = retailers[:insert_at] + (
    "\n\n# Single source of truth for retired IDs and non-prospect core shops.\n"
    f"RETIRED_SHOP_IDS = {retired_text}\n\n"
    f"CORE_SHOPS = {core_text}\n"
) + retailers[insert_at:]

migrated_text = pprint.pformat(MIGRATED_PROSPECTS, width=140, sort_dicts=False)
retailers = retailers.rstrip() + f'''

# Prospects migrated from the former embedded registry, then deduplicated by ID.
_MIGRATED_PROSPECTS = {migrated_text}
ALL_PROSPECTS = list({{
    shop["id"]: shop
    for shop in [*ALL_PROSPECTS, *_MIGRATED_PROSPECTS]
    if shop.get("id") not in RETIRED_SHOP_IDS
}}.values())
del _MIGRATED_PROSPECTS

DIRECT_SEEDS = {{
    shop_id: seeds for shop_id, seeds in DIRECT_SEEDS.items()
    if shop_id not in RETIRED_SHOP_IDS
}}
'''

# monitor.py consumes the retirement registry instead of mutating a second copy.
runner = replace_once(
    runner,
    "import product_catalog\nimport monitor_engine as engine\n",
    "import product_catalog\nimport monitor_engine as engine\nfrom retailer_catalog import RETIRED_SHOP_IDS\n",
    "runner retailer import",
)
retired_start = runner.index("RETIRED_SHOP_IDS = {")
watch_start = runner.index("WATCH_ONLY_SHOP_IDS = set()", retired_start)
runner = runner[:retired_start] + runner[watch_start:]
runner = replace_once(
    runner,
    '''WATCH_ONLY_SHOP_IDS = set()
monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop.get("id") not in RETIRED_SHOP_IDS]
if hasattr(engine, "ALL_CONFIGURED_SHOP_IDS"):
    engine.ALL_CONFIGURED_SHOP_IDS.difference_update(RETIRED_SHOP_IDS)

''',
    '''WATCH_ONLY_SHOP_IDS = set()
_retired_active = {shop.get("id") for shop in monitor.SHOPS} & RETIRED_SHOP_IDS
if _retired_active:
    raise RuntimeError(f"retired shops leaked into active catalog: {sorted(_retired_active)}")

''',
    "runner retired mutation",
)
loop_start = runner.index("for _shop in monitor.SHOPS:")
health_start = runner.index("HEALTH_FILE = Path", loop_start)
runner = runner[:loop_start] + '''for _shop in monitor.SHOPS:
    if _shop.get("id") in {"nosticcards", "lichcards"}:
        _shop["allow_empty"] = True
        _shop["assume_english"] = True
    if _shop.get("id") == "gamesisland":
        _shop["reader_fallback"] = True
    if _shop.get("id") == "tcglove":
        _shop.update({
            "discovery": "/pokemon/pokemon-vorbestellung/",
            "listing_only": True,
            "allow_empty": True,
            "reader_fallback": True,
        })
''' + runner[health_start:]

# Permanent regression tests for structure and the two false-alert classes fixed today.
TESTS.write_text(r'''import os
import subprocess
import sys
import unittest

os.environ.setdefault("NTFY_TOPIC", "structure-test")

from bs4 import BeautifulSoup

import monitor as runner
import monitor_engine as engine
import retailer_catalog


class MonitorStructureTests(unittest.TestCase):
    def test_active_shop_ids_are_unique_and_retired_are_absent(self):
        ids = [shop["id"] for shop in runner.monitor.SHOPS]
        self.assertEqual(len(ids), 149)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(set(ids).isdisjoint(retailer_catalog.RETIRED_SHOP_IDS))

    def test_retailer_catalog_is_single_active_source(self):
        self.assertTrue({shop["id"] for shop in retailer_catalog.CORE_SHOPS}.isdisjoint(retailer_catalog.RETIRED_SHOP_IDS))
        self.assertTrue({shop["id"] for shop in retailer_catalog.ALL_PROSPECTS}.isdisjoint(retailer_catalog.RETIRED_SHOP_IDS))
        self.assertTrue(set(retailer_catalog.DIRECT_SEEDS).isdisjoint(retailer_catalog.RETIRED_SHOP_IDS))

    def test_shopify_tracking_parameters_collapse_to_one_identity(self):
        plain = "https://www.mentastore.com/de/products/pokemon-30th-celebration-elite-trainer-box-eng"
        tracked = plain + "?_pos=1&_sid=abc123&_ss=r&variant=999"
        self.assertEqual(runner._canonical_product_url(plain), runner._canonical_product_url(tracked))

    def test_shopify_collection_path_collapses_in_runner(self):
        direct = "https://shop.example/de/products/pokemon-30th-etb"
        collection = "https://shop.example/de/collections/preorders/products/pokemon-30th-etb?_sid=x"
        self.assertEqual(runner._canonical_product_url(direct), runner._canonical_product_url(collection))

    def test_preorder_stays_preorder_when_shopify_variant_is_available(self):
        original_fetch = engine.monitor.fetch

        class Response:
            def json(self):
                return {
                    "title": "Pokemon 30th Celebration Ultra-Premium Collection Preorder English",
                    "options": [],
                    "variants": [{"title": "Default Title", "available": True, "price": "24999"}],
                }

        try:
            engine.monitor.fetch = lambda *args, **kwargs: Response()
            soup = BeautifulSoup(
                "<main><h1>Pokemon 30th Celebration Ultra-Premium Collection Preorder English</h1>"
                "<button>Add to cart</button></main>",
                "html.parser",
            )
            state, _, _ = engine.monitor.shopify_variant_state(
                "https://shop.example/products/pokemon-30th-upc",
                "",
                soup,
                {"id": "example", "name": "Example", "assume_english": True},
            )
            self.assertEqual(state, "PREORDER")
        finally:
            engine.monitor.fetch = original_fetch

    def test_engine_import_does_not_require_ntfy_secret(self):
        env = os.environ.copy()
        env.pop("NTFY_TOPIC", None)
        result = subprocess.run(
            [sys.executable, "-c", "import monitor_engine; print('ok')"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ok", result.stdout)


if __name__ == "__main__":
    unittest.main()
''', encoding="utf-8")

# CI now exercises monitor structure as well as the product classifier.
if 'python -m pip install --disable-pip-version-check requests beautifulsoup4' not in workflow:
    workflow = replace_once(
        workflow,
        '      - name: Produktkatalog testen\n        run: python -m unittest -v test_product_catalog.py\n',
        '      - name: Test-Abhängigkeiten installieren\n        run: python -m pip install --disable-pip-version-check requests beautifulsoup4\n\n'
        '      - name: Produktkatalog und Monitor-Struktur testen\n        run: python -m unittest -v test_product_catalog.py test_monitor_structure.py\n',
        "catalog workflow test step",
    )
if '      - "test_monitor_structure.py"\n' not in workflow:
    workflow = workflow.replace(
        '      - "test_product_catalog.py"\n',
        '      - "test_product_catalog.py"\n      - "test_monitor_structure.py"\n',
        1,
    )

readme = readme.replace(
    "- `retailer_catalog.py` – zentrale Datenquelle für Händlerdefinitionen und Direct Seeds",
    "- `retailer_catalog.py` – einzige Händler-Datenquelle für Core-Shops, Prospects, Direct Seeds und Retired-IDs",
)
readme = readme.replace(
    "Neue Händler werden als Datenblock in `retailer_catalog.py` ergänzt.",
    "Neue Händler werden ausschließlich als Datenblock in `retailer_catalog.py` ergänzt.",
)

ENGINE.write_text(engine, encoding="utf-8")
RUNNER.write_text(runner, encoding="utf-8")
RETAILERS.write_text(retailers, encoding="utf-8")
TEST_WORKFLOW.write_text(workflow, encoding="utf-8")
README.write_text(readme, encoding="utf-8")

after_ids = active_ids()
if after_ids != before_ids:
    missing = sorted(set(before_ids) - set(after_ids))
    added = sorted(set(after_ids) - set(before_ids))
    raise RuntimeError(f"active shop set changed; missing={missing}, added={added}")

print(f"Structure cleanup prepared safely: {len(after_ids)} active shops unchanged")
print(f"Core shops moved to retailer_catalog: {len(core_shops)}")
print(f"Migrated prospects moved to retailer_catalog: {len(MIGRATED_PROSPECTS)}")
print(f"Retired IDs centralized: {len(RETIRED)}")
