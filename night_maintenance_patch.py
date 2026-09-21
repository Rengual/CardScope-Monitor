from pathlib import Path


def replace_once(path, old, new, label):
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if old not in text:
        raise SystemExit(f"{label}: block not found in {path}")
    p.write_text(text.replace(old, new, 1), encoding="utf-8")


# 1) Asset URLs must never be treated as product pages.
p = Path("monitor.py")
s = p.read_text(encoding="utf-8")
anchor = 'CATALOG_PRODUCTS = {}\nRUN_DEADLINE = None\n'
insert = '''CATALOG_PRODUCTS = {}\nRUN_DEADLINE = None\n\nASSET_EXTENSIONS = (\n    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".avif", ".ico",\n    ".css", ".js", ".mjs", ".map", ".woff", ".woff2", ".ttf", ".otf",\n)\n\n\ndef is_asset_url(url):\n    return urlparse(str(url or "")).path.lower().endswith(ASSET_EXTENSIONS)\n'''
if anchor not in s:
    raise SystemExit("monitor asset anchor missing")
s = s.replace(anchor, insert, 1)

s = s.replace(
'''        known_path = urlparse(known_url).path.lower()\n        if any(marker in known_path for marker in ("/products/", "/product/", "/product-page/", "/p/")):\n''',
'''        known_path = urlparse(known_url).path.lower()\n        if is_asset_url(known_url):\n            continue\n        if any(marker in known_path for marker in ("/products/", "/product/", "/product-page/", "/p/")):\n''', 1)

s = s.replace(
'''            href = a["href"]\n            href_lower = href.lower()\n            label = normalized_text(a.get_text(" ", strip=True))\n''',
'''            href = a["href"]\n            if is_asset_url(href):\n                continue\n            href_lower = href.lower()\n            label = normalized_text(a.get_text(" ", strip=True))\n''', 1)

s = s.replace(
'''            for href, label in discovery_links_from_markdown(response.text):\n                href_lower = href.lower()\n''',
'''            for href, label in discovery_links_from_markdown(response.text):\n                if is_asset_url(href):\n                    continue\n                href_lower = href.lower()\n''', 1)

s = s.replace(
'''        for link in soup.find_all("link", href=True):\n            href = link.get("href", "")\n            if "/products/" in href or "/p/" in href:\n''',
'''        for link in soup.find_all("link", href=True):\n            href = link.get("href", "")\n            if is_asset_url(href):\n                continue\n            if "/products/" in href or "/p/" in href:\n''', 1)

s = s.replace(
'''                        href = normalized_text(re.sub(r"<[^>]+>", "", href))\n                        href_lower = href.lower()\n''',
'''                        href = normalized_text(re.sub(r"<[^>]+>", "", href))\n                        if is_asset_url(href):\n                            continue\n                        href_lower = href.lower()\n''', 1)

# The fallback HTML parser has a second anchor loop.
needle = '''                    for a in soup.find_all("a", href=True):\n                        href = a["href"]\n                        href_lower = href.lower()\n                        label = normalized_text(a.get_text(" ", strip=True))\n'''
replacement = '''                    for a in soup.find_all("a", href=True):\n                        href = a["href"]\n                        if is_asset_url(href):\n                            continue\n                        href_lower = href.lower()\n                        label = normalized_text(a.get_text(" ", strip=True))\n'''
if needle not in s:
    raise SystemExit("monitor fallback anchor loop missing")
s = s.replace(needle, replacement, 1)

# Listing-only must respect the same fallback/relay policy as discovery.
s = s.replace(
'''            listing_response = fetch(discovery_url)\n''',
'''            listing_response = fetch(discovery_url, reader_fallback=shop.get("reader_fallback", False))\n''', 1)
p.write_text(s, encoding="utf-8")


# 2) Shop-specific recovery based on the current live failure modes.
p = Path("run_monitor_v5.py")
s = p.read_text(encoding="utf-8")
old = '''    if _shop.get("id") in {"tcgdistro", "pocketgames", "catchyourcards"}:\n        _shop["reader_fallback"] = True\n    if _shop.get("id") == "tcglove":\n'''
new = '''    if _shop.get("id") in {"tcgdistro", "pocketgames", "catchyourcards"}:\n        _shop["reader_fallback"] = True\n    if _shop.get("id") == "pokeelite":\n        # Collection is reachable from GitHub while detail pages return HTTP 402.\n        # Parse availability directly from the collection cards instead.\n        _shop.update({"listing_only": True, "reader_fallback": True})\n    if _shop.get("id") == "pokegeodude":\n        # The old deep category endpoint intermittently returns HTTP 500. The\n        # storefront homepage exposes the current English 30th sealed products.\n        _shop.update({\n            "discovery": "/",\n            "prospect_discoveries": [{"path": "/"}, {"path": "/sammelkarten/pokemon"}],\n            "listing_only": True,\n            "allow_empty": True,\n            "reader_fallback": True,\n        })\n    if _shop.get("id") == "gamesisland":\n        _shop["reader_fallback"] = True\n    if _shop.get("id") == "tcglove":\n'''
if old not in s:
    raise SystemExit("v5 recovery anchor missing")
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8")


# 3) Normalize non-prices (0 / 0.00) out of the canonical catalog.
p = Path("product_catalog.py")
s = p.read_text(encoding="utf-8")
old = '''        enriched = dict(product)\n        enriched.update(canonical_identity(product.get("title", ""), product.get("url", "")))\n        products[url] = enriched\n'''
new = '''        enriched = dict(product)\n        raw_price = str(enriched.get("price", "") or "").strip().replace(",", ".")\n        try:\n            if raw_price and float(raw_price) <= 0:\n                enriched["price"] = ""\n        except ValueError:\n            pass\n        enriched.update(canonical_identity(product.get("title", ""), product.get("url", "")))\n        products[url] = enriched\n'''
if old not in s:
    raise SystemExit("catalog price anchor missing")
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8")

print("night maintenance source patch applied")
