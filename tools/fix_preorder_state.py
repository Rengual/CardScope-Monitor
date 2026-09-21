from pathlib import Path

path = Path('monitor_engine.py')
text = path.read_text(encoding='utf-8')
old = '''    available = [v for v in english_variants if v.get("available") is True]\n    lower_page = page_text.lower()\n    coming_soon = any(x in lower_page for x in COMING_SOON_MARKERS)\n    preorder = "preorder" in lower_page or "pre-order" in lower_page or "vorbestell" in lower_page\n    state = "COMING_SOON" if coming_soon else ("IN_STOCK" if available else ("PREORDER" if preorder else "OUT_OF_STOCK"))\n\n    if available:\n        variant_text = " ".join(variant_language(v, []) for v in available).lower()\n        if any(x in variant_text for x in LOW_STOCK_MARKERS):\n            state = "LOW_STOCK"\n'''
new = '''    available = [v for v in english_variants if v.get("available") is True]\n\n    # Shopify marks preorder variants as technically available because they can\n    # be added to cart. That must not turn a real preorder into IN_STOCK. Use\n    # only the product detail/title context (not shop-wide navigation) for the\n    # preorder decision, then let stock availability apply to normal products.\n    product_context = normalized_text(f"{title} {product_detail_text(soup)}").lower()\n    coming_soon = any(x in product_context for x in COMING_SOON_MARKERS)\n    preorder = any(x in product_context for x in PREORDER_MARKERS)\n\n    if coming_soon:\n        state = "COMING_SOON"\n    elif preorder:\n        state = "PREORDER"\n    elif available:\n        state = "IN_STOCK"\n    else:\n        state = "OUT_OF_STOCK"\n\n    if state == "IN_STOCK" and available:\n        variant_text = " ".join(variant_language(v, []) for v in available).lower()\n        if any(x in variant_text for x in LOW_STOCK_MARKERS):\n            state = "LOW_STOCK"\n'''
if old not in text:
    if 'product_context = normalized_text(f"{title} {product_detail_text(soup)}")' in text:
        print('Patch already present')
    else:
        raise SystemExit('Shopify state anchor not found')
else:
    text = text.replace(old, new, 1)
    path.write_text(text, encoding='utf-8')

compile(path.read_text(encoding='utf-8'), 'monitor_engine.py', 'exec')
print('Preorder-state patch validated')
