from pathlib import Path

path = Path('monitor_engine.py')
text = path.read_text(encoding='utf-8')

old = '''    {"id": "tcgshop", "name": "TCGshop", "base": "https://www.tcgshop.eu", "discovery": "/", "assume_english": False, "broad_discovery": True, "allow_empty": True},\n    {"id": "pokemonplug", "name": "Pokemon Plug", "base": "https://pokemonplug.com", "discovery": "/collections/30th-anniversary", "assume_english": True},'''
new = '''    {"id": "tcgshop", "name": "TCGshop", "base": "https://www.tcgshop.eu", "discovery": "/pok%C3%A9mon-elite-trainer-boxen", "extra_discoveries": ["/pok%C3%A9mon-collection-boxen"], "assume_english": False, "broad_discovery": True, "discovery_keyword_filter": True, "target_link_filter": True, "allow_empty": True},\n    {"id": "pokemonplug", "name": "Pokemon Plug", "base": "https://pokemonplug.com", "discovery": "/collections/30th-anniversary", "assume_english": True, "target_link_filter": True},'''
if old not in text:
    raise SystemExit('shop config block not found')
text = text.replace(old, new, 1)

old = '    discovery_paths = [shop["discovery"]]\n'
new = '    discovery_paths = [shop["discovery"], *shop.get("extra_discoveries", [])]\n'
if old not in text:
    raise SystemExit('discovery_paths line not found')
text = text.replace(old, new, 1)

marker = '''def process_shop(shop, shop_old, known_product_urls=None):\n    """Check one shop independently so slow shops cannot block the others."""\n'''
helper = '''def target_link_candidate(url, link_title):\n    """Cheap pre-filter for shops whose discovery pages contain many irrelevant products.\n\n    Known target URLs bypass this filter in process_shop. New links are retained\n    only when the anchor text or URL clearly identifies one of the monitored\n    30th ETB/UPC families.\n    """\n    path_text = urlparse(str(url or "")).path.lower().replace("-", " ").replace("_", " ")\n    context = normalized_text(f"{link_title} {path_text}").lower()\n    if not re.search(r"(?:\\b30th\\b|30th celebration|30th anniversary)", context):\n        return False\n    return bool(re.search(\n        r"(?:elite trainer box|\\betb\\b|ultra premium collection|\\bupc\\b|pokemon center.*elite trainer box|pokemon center.*\\betb\\b)",\n        context,\n    ))\n\n\ndef process_shop(shop, shop_old, known_product_urls=None):\n    """Check one shop independently so slow shops cannot block the others."""\n'''
if marker not in text:
    raise SystemExit('process_shop marker not found')
text = text.replace(marker, helper, 1)

old = '''        links = discover_product_links(shop, known_product_urls=known_product_urls)\n        print(f"{len(links)} Produktlinks gefunden")\n'''
new = '''        links = discover_product_links(shop, known_product_urls=known_product_urls)\n        if shop.get("target_link_filter"):\n            known_keys = {\n                str(url).split("?", 1)[0].split("#", 1)[0]\n                for url in (known_product_urls or [])\n            }\n            before_filter = len(links)\n            links = {\n                url: title\n                for url, title in links.items()\n                if url in known_keys or target_link_candidate(url, title)\n            }\n            if len(links) != before_filter:\n                print(f"ZIELFILTER: {before_filter} -> {len(links)} Produktlinks")\n        print(f"{len(links)} Produktlinks gefunden")\n'''
if old not in text:
    raise SystemExit('process_shop discovery block not found')
text = text.replace(old, new, 1)

path.write_text(text, encoding='utf-8')
print('patched monitor_engine.py')
