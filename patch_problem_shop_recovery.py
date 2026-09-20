from pathlib import Path


def replace_once(path, old, new, label):
    p = Path(path)
    s = p.read_text(encoding='utf-8')
    if old not in s:
        raise SystemExit(f'{label}: expected block not found in {path}')
    p.write_text(s.replace(old, new, 1), encoding='utf-8')


# 1) Reader fallback is useful not only for 403/423, but also for SSL failures,
# 5xx responses, timeouts and empty responses. It is still opt-in per shop.
replace_once(
    'monitor.py',
    '    if reader_fallback and blocked_status in (403, 423):\n',
    '    if reader_fallback:\n',
    'reader fallback condition',
)
replace_once(
    'monitor.py',
    '        last_error = RuntimeError(\n            f"direct HTTP {blocked_status}; reader fallbacks failed: " + " | ".join(reader_errors)\n        )\n',
    '        last_error = RuntimeError(\n            f"direct fetch failed ({last_error}); reader fallbacks failed: " + " | ".join(reader_errors)\n        )\n',
    'reader fallback error',
)

# 2) Prospect shops may use reader fallback. Parse reader Markdown links in
# addition to HTML anchors, otherwise a successful proxy response looks empty.
p = Path('german_prospects.py')
s = p.read_text(encoding='utf-8')
s = s.replace('            "reader_fallback": False,\n', '            "reader_fallback": True,\n', 1)
s = s.replace(
    '                response = monitor.fetch(url, attempts=1, reader_fallback=False)\n',
    '                response = monitor.fetch(url, attempts=1, reader_fallback=True)\n',
    1,
)
old = '''            soup = BeautifulSoup(response.text, "html.parser")
            for anchor in soup.find_all("a", href=True):
                label = monitor.normalized_text(anchor.get_text(" ", strip=True))
                href = anchor.get("href", "")
                context = f"{label} {href}"
'''
new = '''            soup = BeautifulSoup(response.text, "html.parser")
            candidates = [
                (anchor.get("href", ""), monitor.normalized_text(anchor.get_text(" ", strip=True)))
                for anchor in soup.find_all("a", href=True)
            ]
            if getattr(response, "_reader_fallback", False):
                candidates.extend(monitor.discovery_links_from_markdown(response.text))

            for href, label in candidates:
                if getattr(response, "_reader_fallback", False):
                    href = monitor.normalize_reader_link(href, shop["base"])
                context = f"{label} {href}"
'''
if old not in s:
    raise SystemExit('prospect discovery anchor block not found')
s = s.replace(old, new, 1)
p.write_text(s, encoding='utf-8')

# 3) The three historically blocked shops are valuable. Seed verified current
# official product URLs so catalog protection cannot make them disappear when
# collection/search endpoints are protected.
p = Path('run_monitor_v2.py')
s = p.read_text(encoding='utf-8')
marker = 'BLOCKED = {"tcgdistro", "pocketgames", "catchyourcards"}\n'
addition = '''BLOCKED = {"tcgdistro", "pocketgames", "catchyourcards"}
STATIC_BLOCKED_PRODUCTS = {
    "tcgdistro": [
        ("/products/pokemon-30th-anniversary-etb-pre-order-english", "POKEMON 30TH ANNIVERSARY ETB PRE ORDER - ENGLISH"),
        ("/de/products/pokemon-3oth-anniversary-upc-pre-order-english", "POKEMON 30TH ANNIVERSARY UPC PRE ORDER - ENGLISH"),
        ("/de/products/pokemon-30th-anniversary-booster-bundle-box-x25-bundles-pre-order-english", "POKEMON 30TH ANNIVERSARY BOOSTER BUNDLE BOX (X25 BUNDLES) PRE ORDER - ENGLISH"),
        ("/de/products/pokemon-3oth-anniversary-upc-sealed-case-x4-upc-pre-order-english", "POKEMON 30TH ANNIVERSARY UPC SEALED CASE (X4 UPC) PRE ORDER - ENGLISH"),
        ("/de/products/pokemon-30th-anniversary-etb-case-pre-order-x10-etb-english", "POKEMON 30TH ANNIVERSARY ETB CASE PRE ORDER (X10 ETB) - ENGLISH"),
    ],
    "pocketgames": [
        ("/products/30th-anniversary-elite-trainer-box", "Pokemon 30th Anniversary Elite Trainer Box English"),
        ("/products/30th-anniversary-ex-box", "Pokemon 30th Anniversary ex Box English"),
        ("/products/30th-anniversary-binder-collection", "Pokemon 30th Anniversary Binder Collection English"),
        ("/products/30th-anniversary-poster-collection", "Pokemon 30th Anniversary Poster Collection English"),
        ("/products/30th-anniversary-2-pack-blister", "Pokemon 30th Anniversary 2-Pack Blister English"),
    ],
}
'''
if marker not in s:
    raise SystemExit('blocked marker not found')
s = s.replace(marker, addition, 1)
old = '''def discover(shop, known_product_urls=None):
    if shop["id"] not in BLOCKED:
'''
new = '''def discover(shop, known_product_urls=None):
    if shop["id"] in BLOCKED:
        shop["reader_fallback"] = True
        if shop["id"] == "catchyourcards":
            extra = [
                "/",
                "/categorie/pokemon/speciale-boxen/",
                "/categorie/pokemon/booster-bundle/",
                "/categorie/pokemon/mini-tins/",
                "/type-spel/mini-tin/",
            ]
            fallbacks = shop.setdefault("fallback_discoveries", [])
            for path in extra:
                if path not in fallbacks:
                    fallbacks.append(path)

    if shop["id"] not in BLOCKED:
'''
if old not in s:
    raise SystemExit('blocked discover entry not found')
s = s.replace(old, new, 1)
old = '''    links = {}
    first_error = None
    try:
        links.update(BASE_DISCOVER(shop, known_product_urls=known_product_urls))
    except Exception as exc:
        first_error = exc

    if shop["id"] in {"tcgdistro", "pocketgames"}:
'''
new = '''    links = {}
    first_error = None
    try:
        links.update(BASE_DISCOVER(shop, known_product_urls=known_product_urls))
    except Exception as exc:
        first_error = exc

    for path, title in STATIC_BLOCKED_PRODUCTS.get(shop["id"], []):
        url = clean_url(urljoin(shop["base"], path))
        if same_shop_host(url, shop["base"]):
            links.setdefault(url, title)

    if shop["id"] in {"tcgdistro", "pocketgames"}:
'''
if old not in s:
    raise SystemExit('blocked seed insertion point not found')
s = s.replace(old, new, 1)
p.write_text(s, encoding='utf-8')

# 4) Core stores that are demonstrably reachable should not be marked broken
# merely because zero products survive the strict official whitelist. Their
# English routes/variants are verified separately and non-English titles are
# still rejected by product_catalog v5.
p = Path('run_monitor_v5.py')
s = p.read_text(encoding='utf-8')
marker = 'monitor = run_monitor_v4.monitor\n'
addition = '''monitor = run_monitor_v4.monitor

RETIRED_SHOP_IDS = {"spielwarenkroemer"}
monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop.get("id") not in RETIRED_SHOP_IDS]
if hasattr(run_monitor_v4, "ALL_CONFIGURED_SHOP_IDS"):
    run_monitor_v4.ALL_CONFIGURED_SHOP_IDS.difference_update(RETIRED_SHOP_IDS)

for _shop in monitor.SHOPS:
    if _shop.get("id") in {"nosticcards", "pokeelite", "lichcards"}:
        _shop["allow_empty"] = True
        _shop["assume_english"] = True
    if _shop.get("id") in {"tcgdistro", "pocketgames", "catchyourcards"}:
        _shop["reader_fallback"] = True
'''
if marker not in s:
    raise SystemExit('v5 monitor marker not found')
s = s.replace(marker, addition, 1)
p.write_text(s, encoding='utf-8')

# 5) Prevent already-retired/unconfigured legacy rows from being resurrected
# by a concurrent status merge.
p = Path('merge_status.py')
s = p.read_text(encoding='utf-8')
marker = 'import product_catalog\n\n\n'
addition = 'import product_catalog\n\n\nRETIRED_SHOP_IDS = {"squarecard", "spielwarenkroemer"}\n\n\n'
if marker not in s:
    raise SystemExit('merge import marker not found')
s = s.replace(marker, addition, 1)
old = '    for shop_id in sorted(shop_ids):\n'
new = '    for shop_id in sorted(shop_ids - RETIRED_SHOP_IDS):\n'
if old not in s:
    raise SystemExit('merge shop loop not found')
s = s.replace(old, new, 1)
p.write_text(s, encoding='utf-8')

print('problem-shop recovery patch applied')
