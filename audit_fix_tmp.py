from pathlib import Path


def replace_once(path, old, new, label):
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if old not in text:
        raise RuntimeError(f"{label}: expected source block not found")
    p.write_text(text.replace(old, new, 1), encoding="utf-8")


replace_once(
    "retailer_catalog.py",
    " {'id': 'lichcards',\n  'name': 'Lichcards',\n  'base': 'https://lichcards.nl',\n  'discovery': '/en/search?q=30th%20Celebration',\n  'assume_english': False,\n  'target_link_filter': True},",
    " {'id': 'lichcards',\n  'name': 'Lichcards',\n  'base': 'https://lichcards.nl',\n  'discovery': '/en/search?q=30th%20Celebration',\n  'assume_english': False,\n  'target_link_filter': True,\n  'direct_seeds': ['https://lichcards.nl/products/pokemon-tcg-30th-celebration-elite-trainer-box-english',\n                   'https://lichcards.nl/products/pokemon-tcg-30th-celebration-ultra-premium-collection-day-espeon-ex-english',\n                   'https://lichcards.nl/en/products/pokemon-tcg-30th-celebration-ultra-premium-collection-night-umbreon-ex-english']},",
    "Lichcards seeds",
)

replace_once(
    "retailer_catalog.py",
    " {'id': 'feenturm',\n  'name': 'Feenturm',\n  'base': 'https://feenturm.de',\n  'discovery': '/search?q=30th&type=product',\n  'prospect_discoveries': [{'path': '/search?q=30th&type=product'}, {'path': '/collections/pokemon'}]},",
    " {'id': 'feenturm',\n  'name': 'Feenturm',\n  'base': 'https://feenturm.de',\n  'discovery': '/search?q=30th&type=product',\n  'direct_seeds': ['https://feenturm.de/products/pokemon-tcg-30th-celebration-elite-trainer-box-deutsch-jetzt-vorbestellen-kopie'],\n  'prospect_discoveries': [{'path': '/search?q=30th&type=product'}, {'path': '/collections/pokemon'}]},",
    "Feenturm seed",
)

replace_once(
    "product_catalog.py",
    '    if product_id == "ULTRA_PREMIUM_COLLECTION":\n        return True\n',
    '    if product_id == "ULTRA_PREMIUM_COLLECTION":\n        mixed_family = re.search(r"\\b(?:booster bundle|mini tin|tech sticker|battle deck|figure collection|ex box|binder|poster|blister)\\b", context, re.I)\n        return not bool(mixed_family)\n',
    "UPC mixed bundle filter",
)

replace_once(
    "product_catalog.py",
    '    if is_case and quantity == 1:\n        quantity = 0\n',
    '    if is_case and quantity == 1:\n        trailing_quantity = re.search(rf"\\b(\\d{{1,3}})\\s*(?:etbs?|upcs?|boxes?|units?|pcs?|stuck|stueck)\\b", text, re.I)\n        quantity = max(1, int(trailing_quantity.group(1))) if trailing_quantity else 0\n',
    "case trailing quantity",
)

replace_once(
    "monitor_engine.py",
    '    if is_excluded_language(f"{title_text} {url}"):\n        return False\n\n    if shop.get("assume_english") or "/en/" in lower_url or lower_url.startswith("https://en."):\n',
    '    if is_excluded_language(title_text):\n        return False\n    if is_excluded_language(url) and not is_english_context(title_text):\n        return False\n\n    if shop.get("assume_english") or "/en/" in lower_url or lower_url.startswith("https://en."):\n',
    "base language stale slug override",
)

replace_once(
    "monitor_engine.py",
    '    known_link_count = len(links)\n    dynamic_link_count = 0\n',
    '    for seed in shop.get("direct_seeds", []):\n        seed_url = urljoin(shop["base"], seed).split("?")[0].split("#")[0]\n        seed_path = urlparse(seed_url).path.lower()\n        if urlparse(seed_url).netloc == urlparse(shop["base"]).netloc and any(marker in seed_path for marker in ("/products/", "/product/", "/product-page/", "/p/")):\n            links.setdefault(seed_url, "")\n\n    known_link_count = len(links)\n    dynamic_link_count = 0\n',
    "core direct seeds",
)

replace_once(
    "monitor_engine.py",
    '    if is_excluded_language(f"{title} {url}"):\n        return None\n\n    return {\n',
    '    if is_excluded_language(title):\n        return None\n    if is_excluded_language(url) and not is_english_context(title):\n        return None\n\n    return {\n',
    "final inspect stale slug override",
)

replace_once(
    "monitor_engine.py",
    '            if _explicit_non_english(monitor, f"{title_text} {url}"):\n                return False\n\n            clean_url = url.split("?", 1)[0]\n',
    '            if _explicit_non_english(monitor, title_text):\n                return False\n            if _explicit_non_english(monitor, url) and not monitor.is_english_context(title_text):\n                return False\n\n            clean_url = url.split("?", 1)[0]\n',
    "prospect relevance stale slug override",
)

replace_once(
    "monitor_engine.py",
    '            if shop.get("prospect"):\n                if _explicit_non_english(monitor, f"{title} {url}"):\n                    return None\n                if shop.get("sealed_only") and not _looks_sealed(f"{title} {url}"):\n',
    '            if shop.get("prospect"):\n                if _explicit_non_english(monitor, title):\n                    return None\n                if _explicit_non_english(monitor, url) and not monitor.is_english_context(title):\n                    return None\n                if shop.get("sealed_only") and not _looks_sealed(f"{title} {url}"):\n',
    "prospect inspect stale slug override",
)

p = Path("test_product_catalog.py")
s = p.read_text(encoding="utf-8")
if "test_retailer_upc_booster_bundle_is_rejected" not in s:
    anchor = '    def test_booster_display_is_not_official_family(self):\n'
    extra = (
        '    def test_retailer_upc_booster_bundle_is_rejected(self):\n'
        '        title = "Pokemon 30th Celebration Ultra Premium Collection Espeon + Booster Bundle English"\n'
        '        url = "https://shop.example/products/30th-upc-espeon-booster-bundle"\n'
        '        self.assertFalse(catalog.candidate_allowed(title, url))\n\n'
        '    def test_upc_day_night_set_remains_allowed(self):\n'
        '        title = "Pokemon 30th Celebration Ultra Premium Collection Day + Night Set English"\n'
        '        self.assertTrue(catalog.candidate_allowed(title))\n\n'
        '    def test_case_quantity_can_appear_at_end_of_title(self):\n'
        '        item = catalog.canonical_identity("Sealed Case Pokemon 30th Celebration Elite Trainer Box ENG 10 Stück")\n'
        '        self.assertEqual(item["packaging"], "CASE")\n'
        '        self.assertEqual(item["pack_quantity"], 10)\n\n'
    )
    if anchor not in s:
        raise RuntimeError("product test anchor not found")
    p.write_text(s.replace(anchor, extra + anchor, 1), encoding="utf-8")

p = Path("test_monitor_structure.py")
s = p.read_text(encoding="utf-8")
if "test_manual_audit_direct_targets_are_configured" not in s:
    anchor = '    def test_allow_empty_unreachable_is_not_probed_twice(self):\n'
    extra = (
        '    def test_manual_audit_direct_targets_are_configured(self):\n'
        '        shops = {shop["id"]: shop for shop in runner.monitor.SHOPS}\n'
        '        self.assertGreaterEqual(len(shops["lichcards"].get("direct_seeds", [])), 3)\n'
        '        self.assertTrue(shops["feenturm"].get("direct_seeds"))\n'
        '        self.assertIn("nettoonline", retailer_catalog.RETIRED_SHOP_IDS)\n\n'
        '    def test_explicit_english_title_overrides_stale_german_slug(self):\n'
        '        self.assertTrue(engine.monitor.product_is_relevant(\n'
        '            "Pokemon TCG - 30th Celebration Elite Trainer Box – Englisch",\n'
        '            "Sprache: Englisch",\n'
        '            {"id": "feenturm-test", "name": "Feenturm Test", "prospect": True},\n'
        '            "https://example.test/products/pokemon-30th-elite-trainer-box-deutsch-kopie",\n'
        '        ))\n\n'
    )
    if anchor not in s:
        raise RuntimeError("structure test anchor not found")
    p.write_text(s.replace(anchor, extra + anchor, 1), encoding="utf-8")

print("audit patch applied")
