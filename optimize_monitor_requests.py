from pathlib import Path

path = Path("monitor_engine.py")
text = path.read_text(encoding="utf-8")

old = '''def shopify_variant_state(url, page_html, soup, shop):
    product_js = url.rstrip("/") + ".js"
    try:
        r = fetch(product_js, attempts=2)
        obj = r.json()
    except Exception:
        return None
'''
new = '''def shopify_variant_state(url, page_html, soup, shop, product_obj=None):
    # Only Shopify product URLs expose the public <product>.js endpoint. The
    # old implementation tried it for every retailer/product, which doubled
    # requests and added retries on non-Shopify stores.
    if product_obj is None:
        if "/products/" not in urlparse(url).path.lower():
            return None
        product_js = url.rstrip("/") + ".js"
        try:
            r = fetch(product_js, attempts=1)
            obj = r.json()
        except Exception:
            return None
    else:
        obj = product_obj
'''
if old not in text:
    raise SystemExit("shopify_variant_state anchor not found")
text = text.replace(old, new, 1)

anchor = '''def inspect_product(shop, url, link_title):
    response = fetch(url, reader_fallback=shop.get("reader_fallback", False))
'''
replacement = '''def shopify_fast_product(shop, url, link_title, obj):
    """Resolve confident Shopify states from the public product JSON alone.

    We only short-circuit when language, target family and stock state are
    unambiguous. Ambiguous sold-out/coming-soon products still use the HTML
    page so no existing state detail is lost.
    """
    if not isinstance(obj, dict):
        return None

    title = normalized_text(obj.get("title") or link_title)
    product_context = f"{title} {url}".lower()
    if not any(term in product_context for term in ("30th celebration", "30th-celebration", "30th anniversary")):
        return None
    if is_excluded_language(f"{title} {url}"):
        return None

    variants = obj.get("variants") or []
    if not variants:
        return None
    option_names = obj.get("options") or []

    english_variants = []
    for variant in variants:
        context = variant_language(variant, option_names)
        if not is_excluded_language(context) and is_english_context(context):
            english_variants.append(variant)

    if not english_variants:
        lower_url = url.lower()
        if shop.get("assume_english") or "/en/" in lower_url or lower_url.startswith("https://en.") or is_english_context(title):
            english_variants = variants
        else:
            return None

    available = [variant for variant in english_variants if variant.get("available") is True]
    if available:
        state = "IN_STOCK"
        variant_text = " ".join(variant_language(variant, []) for variant in available).lower()
        if any(marker in variant_text for marker in LOW_STOCK_MARKERS):
            state = "LOW_STOCK"
    elif any(marker in title.lower() for marker in PREORDER_MARKERS):
        state = "PREORDER"
    else:
        # HTML may distinguish sold out from coming soon/preorder.
        return None

    price = ""
    for variant in english_variants:
        if variant.get("price") is not None:
            price = str(variant["price"])
            break

    return {
        "shop": shop["name"],
        "shop_id": shop["id"],
        "title": title,
        "url": url,
        "state": state,
        "available": state in {"IN_STOCK", "LOW_STOCK"},
        "price": price,
    }


def inspect_product(shop, url, link_title):
    # Shopify exposes title/variant/availability as lightweight JSON. Probe it
    # first for real /products/ URLs; confident states avoid the much heavier
    # HTML request. If it is ambiguous, reuse the same JSON after fetching HTML
    # instead of requesting the .js endpoint a second time.
    shopify_obj = None
    if "/products/" in urlparse(url).path.lower():
        try:
            r = fetch(url.rstrip("/") + ".js", attempts=1)
            candidate = r.json()
            if isinstance(candidate, dict):
                shopify_obj = candidate
                fast_product = shopify_fast_product(shop, url, link_title, candidate)
                if fast_product:
                    return fast_product
        except Exception:
            shopify_obj = None

    response = fetch(url, reader_fallback=shop.get("reader_fallback", False))
'''
if anchor not in text:
    raise SystemExit("inspect_product anchor not found")
text = text.replace(anchor, replacement, 1)

old_call = '''    state_data = shopify_variant_state(url, response.text, soup, shop)
'''
new_call = '''    state_data = shopify_variant_state(url, response.text, soup, shop, product_obj=shopify_obj)
'''
if old_call not in text:
    raise SystemExit("shopify state call anchor not found")
text = text.replace(old_call, new_call, 1)

path.write_text(text, encoding="utf-8")
print("Applied Shopify/non-Shopify request optimization")
