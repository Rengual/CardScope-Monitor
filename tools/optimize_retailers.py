from pathlib import Path

CATALOG = Path('retailer_catalog.py')
TESTS = Path('test_monitor_structure.py')

TARGET_FILTER_SHOPS = (
    'cardcorner',
    'bazaarofmagic',
    'lichcards',
    'danihagebeuk',
    'kingcards',
)


def shop_block(text: str, shop_id: str):
    needle = "{'id': '" + shop_id + "'"
    start = text.find(needle)
    if start < 0:
        raise RuntimeError(f'shop not found: {shop_id}')
    next_start = text.find("\n {'id': '", start + len(needle))
    if next_start < 0:
        next_start = len(text)
    return start, next_start, text[start:next_start]


def add_bool_flag(text: str, shop_id: str, key: str) -> str:
    start, end, block = shop_block(text, shop_id)
    if f"'{key}': True" in block:
        return text
    close = block.rfind('}')
    if close < 0:
        raise RuntimeError(f'cannot find outer dict end: {shop_id}')
    block = block[:close] + f",\n  '{key}': True" + block[close:]
    return text[:start] + block + text[end:]


catalog = CATALOG.read_text(encoding='utf-8')

for shop_id in TARGET_FILTER_SHOPS:
    catalog = add_bool_flag(catalog, shop_id, 'target_link_filter')

catalog = add_bool_flag(catalog, 'saturn', 'listing_only')
CATALOG.write_text(catalog, encoding='utf-8')

# Add a permanent guard so these targeted performance choices cannot silently
# disappear during later refactors.
tests = TESTS.read_text(encoding='utf-8')
marker = "    def test_engine_import_does_not_require_ntfy_secret(self):\n"
method = """    def test_targeted_retailer_optimizations_are_configured(self):
        shops = {shop[\"id\"]: shop for shop in runner.monitor.SHOPS}
        self.assertTrue(shops[\"saturn\"].get(\"listing_only\"))
        for shop_id in (\"cardcorner\", \"bazaarofmagic\", \"lichcards\", \"danihagebeuk\", \"kingcards\"):
            self.assertTrue(shops[shop_id].get(\"target_link_filter\"), shop_id)

"""
if 'def test_targeted_retailer_optimizations_are_configured' not in tests:
    if marker not in tests:
        raise RuntimeError('test insertion marker missing')
    tests = tests.replace(marker, method + marker, 1)
TESTS.write_text(tests, encoding='utf-8')

print('Applied targeted retailer optimization flags.')
