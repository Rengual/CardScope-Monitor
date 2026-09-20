from pathlib import Path

p = Path("product_catalog.py")
s = p.read_text(encoding="utf-8")

replacements = [
    (
        '            r"\\bsticker[ -]?(?:collection|kollektion)\\b",\n',
        '            r"\\bsticker[ -]?(?:collection|kollektion)\\b",\n'
        '            r"\\btech[ -]?sticker[ -]?(?:blister|box)\\b",\n',
    ),
    (
        '            r"\\b2er[ -]?blister\\b",\n',
        '            r"\\b2er[ -]?blister\\b",\n'
        '            r"\\b2[ -]?booster[ -]?blister\\b",\n',
    ),
    (
        '        "patterns": (r"\\bposter[ -]?(?:collection|kollektion)\\b",),\n',
        '        "patterns": (\n'
        '            r"\\bposter[ -]?(?:collection|kollektion)\\b",\n'
        '            r"\\bposter[ -]?box\\b",\n'
        '        ),\n',
    ),
    (
        '            r"\\bex[ -]?box\\b",\n',
        '            r"\\bex[ -]?box\\b",\n'
        '            r"\\bex[ -]?(?:collection|kollektion)\\b",\n',
    ),
]

for old, new in replacements:
    if old not in s:
        raise SystemExit(f"expected alias block not found: {old!r}")
    s = s.replace(old, new, 1)

s = s.replace("(?:collection|kollektion)", "(?:collection|kollektionen?)")
s = s.replace(
    '    "dragon ball", "digimon", "flesh and blood", "fab tcg",\n',
    '    "dragon ball", "digimon", "flesh and blood", "fab tcg", "jurassic park",\n',
    1,
)
p.write_text(s, encoding="utf-8")

t = Path("test_product_catalog.py")
tests = t.read_text(encoding="utf-8")
marker = '\n\nif __name__ == "__main__":\n'
addition = '''

    def test_official_retailer_aliases_are_normalized(self):
        cases = {
            "POSTER_COLLECTION": "Pokemon 30th Anniversary Celebration Poster Box Englisch",
            "TECH_STICKER_COLLECTION": "Pokemon 30th Celebration Tech Sticker Blister Lucario EN",
            "TWO_PACK_BLISTER": "Pokemon 30th Celebration 2 Booster Blister Eevee EN",
            "EX_BOX": "Pokemon 30th Celebration ex Collection EN",
            "ULTRA_PREMIUM_COLLECTION": "Pokemon 30 Jahre Ultra-Premium-Kollektionen Nacht englisch",
        }
        for expected, title in cases.items():
            with self.subTest(expected=expected, title=title):
                self.assertEqual(catalog.detect_product_type(title), expected)
                self.assertTrue(catalog.candidate_allowed(title))

    def test_ex_tin_is_not_an_official_family(self):
        product = {
            "shop": "Example",
            "shop_id": "example",
            "title": "Pokemon 30th Celebration Sylveon ex Tin English",
            "url": "https://example.test/products/pokemon-30th-sylveon-ex-tin-en",
            "state": "PREORDER",
            "available": False,
            "price": "39.99",
        }
        self.assertIsNone(catalog.enrich_product(product))
        self.assertFalse(catalog.candidate_allowed(product["title"], product["url"]))
'''

if "test_official_retailer_aliases_are_normalized" not in tests:
    if marker not in tests:
        raise SystemExit("test insertion marker not found")
    tests = tests.replace(marker, addition + marker, 1)
    t.write_text(tests, encoding="utf-8")
