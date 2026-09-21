import builtins
import json
import os
import re
import threading
from urllib.parse import quote, urljoin, urlparse

import monitor_discovery as run_monitor


monitor = run_monitor.monitor
BASE_DISCOVER = monitor.discover_product_links
BASE_INSPECT = monitor.inspect_product
BASE_PROCESS_SHOP = monitor.process_shop
BASE_IS_EXCLUDED_LANGUAGE = monitor.is_excluded_language
BASE_SHOPIFY_VARIANT_STATE = monitor.shopify_variant_state
PREDICTIVE_PRODUCTS = {}
WP_SEARCH_PRODUCTS = {}
BLOCKED = {"tcgdistro", "pocketgames", "catchyourcards"}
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
LOG_CONTEXT = threading.local()
PRINT_LOCK = threading.Lock()
ORIGINAL_PRINT = builtins.print


# Expand the generic stock vocabulary with phrases confirmed on German TCG,
# toy and hobby shops. Negative/coming-soon markers are evaluated before
# positive markers by monitor.availability_from_text(), so phrases such as
# "nicht verfügbar" cannot be mistaken for "verfügbar".
monitor.STOCK_TRUE.update({
    "sofort verfügbar",
    "sofort lieferbar",
    "bestellbar / lieferbar",
    "online verfügbar",
    "lieferbar in",
})
monitor.STOCK_FALSE.update({
    "momentan nicht verfügbar",
    "aktuell nicht auf lager",
    "derzeit nicht auf lager",
    "nicht verfügbar",
    "nicht lieferbar",
})
monitor.LOW_STOCK_MARKERS.update({
    "knapper lagerbestand",
    "begrenzter vorrat",
    "wenig auf lager",
})
monitor.PREORDER_MARKERS.update({
    "vorverkauf",
    "vorverkaufsartikel",
    "vorbestellbar",
})
monitor.COMING_SOON_MARKERS.update({
    "verfügbar ab:",
    "verfügbar ab ",
})


def contextual_print(*args, **kwargs):
    """Prefix worker-thread output with the shop name and serialize writes."""
    shop_name = getattr(LOG_CONTEXT, "shop_name", None)
    if shop_name:
        if args and isinstance(args[0], str) and args[0].startswith("\n"):
            args = (f"\n[{shop_name}] {args[0][1:]}",) + args[1:]
        else:
            args = (f"[{shop_name}]",) + args
    kwargs.setdefault("flush", True)
    with PRINT_LOCK:
        ORIGINAL_PRINT(*args, **kwargs)


builtins.print = contextual_print


def clean_url(url):
    return str(url or "").split("?", 1)[0].split("#", 1)[0]


def host_variants(base):
    p = urlparse(base)
    hosts = [p.netloc]
    if p.netloc.startswith("www."):
        hosts.append(p.netloc[4:])
    else:
        hosts.append("www." + p.netloc)
    out = []
    for host in hosts:
        candidate = f"{p.scheme}://{host}"
        if candidate not in out:
            out.append(candidate)
    return out


def same_shop_host(url, base):
    a = urlparse(url).netloc.lower().removeprefix("www.")
    b = urlparse(base).netloc.lower().removeprefix("www.")
    return bool(a and a == b)


def handle_from_url(url):
    parts = urlparse(url).path.strip("/").split("/")
    if "products" not in parts:
        return ""
    i = parts.index("products")
    return parts[i + 1] if i + 1 < len(parts) else ""


def strict_is_excluded_language(text):
    """Reject explicit German SKU markers without confusing a .de host/locale."""
    if BASE_IS_EXCLUDED_LANGUAGE(text):
        return True
    t = monitor.normalized_text(text).lower()
    # Common title markers: (DE), [DE], | DE, - DE, / DE.
    if re.search(r"(?:\(|\[|\||(?:^|\s)[-–—/]\s*)de(?:\)|\]|\s|$)", t, re.I):
        return True
    if re.search(r"\b(?:deutsche\s+(?:version|ausgabe)|sprache\s*[:\-]?\s*deutsch)\b", t, re.I):
        return True
    # Product-handle language suffix, e.g. .../pokemon-30-jahre-etb-de.
    for token in re.findall(r"https?://[^\s]+", t):
        path = urlparse(token).path.lower()
        if re.search(r"/(?:products?|product-page|p)/[^/?#]*(?:-|_)de(?:/|$)", path):
            return True
    return False


monitor.is_excluded_language = strict_is_excluded_language


def strict_shopify_variant_state(url, page_html, soup, shop):
    """Explicit product-page sold-out status overrides a generic preorder label."""
    result = BASE_SHOPIFY_VARIANT_STATE(url, page_html, soup, shop)
    if not result:
        return result
    state, title, price = result
    detail_text = monitor.product_detail_text(soup)
    detail_state = monitor.availability_from_text(detail_text)

    # Some shops keep "pre-order" in the product title after the allocation is
    # sold through. In that case the page's explicit sold-out marker is the
    # authoritative signal.
    if detail_state == "OUT_OF_STOCK" and state in {"PREORDER", "COMING_SOON"}:
        state = "OUT_OF_STOCK"
    elif detail_state == "COMING_SOON" and state == "PREORDER":
        state = "COMING_SOON"
    elif detail_state == "LOW_STOCK" and state == "IN_STOCK":
        state = "LOW_STOCK"
    return state, title, price


monitor.shopify_variant_state = strict_shopify_variant_state


def is_30th(text):
    t = monitor.normalized_text(text).lower()
    return bool(re.search(r"\b30th\b", t) or "30th-anniversary" in t or "30th-celebration" in t)


def verify_allow_empty_reachable(shop):
    """Only accept an empty result when at least one discovery endpoint really answered."""
    paths = [shop["discovery"], *shop.get("fallback_discoveries", [])]
    seen = set()
    last_error = None
    for path in paths:
        url = urljoin(shop["base"], path)
        if url in seen:
            continue
        seen.add(url)
        try:
            monitor.fetch(
                url,
                attempts=1,
                reader_fallback=shop.get("reader_fallback", False),
            )
            return True, url
        except Exception as exc:
            last_error = exc
    return False, last_error


def add_predictive_products(shop, links):
    if shop["id"] not in {"tcgdistro", "pocketgames"}:
        return
    queries = ["30th", "30th Anniversary", "30th Celebration"]
    for base in host_variants(shop["base"]):
        for q in queries:
            path = (
                "/search/suggest.json?q=" + quote(q)
                + "&resources[type]=product&resources[limit]=10"
            )
            try:
                r = monitor.fetch(urljoin(base, path), attempts=1, reader_fallback=False)
                data = r.json()
            except Exception:
                continue
            products = (((data or {}).get("resources") or {}).get("results") or {}).get("products") or []
            added = 0
            for item in products:
                title = monitor.normalized_text(item.get("title", ""))
                raw_url = item.get("url") or item.get("handle") or ""
                if raw_url and not str(raw_url).startswith("http"):
                    if str(raw_url).startswith("/"):
                        url = clean_url(urljoin(shop["base"], raw_url))
                    else:
                        url = clean_url(urljoin(shop["base"], f"/products/{raw_url}"))
                else:
                    url = clean_url(raw_url)
                if not url or not same_shop_host(url, shop["base"]) or not is_30th(f"{title} {url}"):
                    continue
                links.setdefault(url, title)
                PREDICTIVE_PRODUCTS[url] = item
                added += 1
            if added:
                print(f"Predictive-Search-Fallback: {added} Produkte")
                return


def add_shopify_atom(shop, links):
    if shop["id"] == "pocketgames":
        paths = ["/collections/pre-orders.atom", "/collections/all.atom", "/products.atom"]
    elif shop["id"] == "tcgdistro":
        paths = ["/de/collections/pokemon-etb.atom", "/collections/pokemon-etb.atom", "/products.atom"]
    else:
        return
    for base in host_variants(shop["base"]):
        for path in paths:
            try:
                r = monitor.fetch(urljoin(base, path), attempts=1, reader_fallback=False)
            except Exception:
                continue
            added = 0
            for entry in re.findall(r"<entry\b.*?</entry>", r.text, re.I | re.S):
                title_m = re.search(r"<title[^>]*>(.*?)</title>", entry, re.I | re.S)
                href_m = re.search(r"<link[^>]+href=[\"']([^\"']+)[\"']", entry, re.I | re.S)
                title = monitor.normalized_text(re.sub(r"<[^>]+>", "", title_m.group(1))) if title_m else ""
                href = href_m.group(1) if href_m else ""
                if not href or not is_30th(f"{title} {href}"):
                    continue
                url = clean_url(urljoin(shop["base"], href))
                if same_shop_host(url, shop["base"]):
                    links.setdefault(url, title)
                    added += 1
            if added:
                print(f"Atom-Fallback: {added} Produkte")
                return


def add_wp_rest_search(shop, links):
    if shop["id"] != "catchyourcards":
        return
    endpoints = [
        "/?rest_route=/wc/store/v1/products&search=30th&per_page=100",
        "/?rest_route=/wc/store/v1/products&search=Celebration&per_page=100",
        "/?rest_route=/wp/v2/search&search=30th&per_page=100&subtype=product",
        "/wp-json/wp/v2/search?search=30th&per_page=100&subtype=product",
    ]
    for base in host_variants(shop["base"]):
        for path in endpoints:
            try:
                r = monitor.fetch(urljoin(base, path), attempts=1, reader_fallback=False)
                data = r.json()
            except Exception:
                continue
            if not isinstance(data, list):
                continue
            added = 0
            for item in data:
                title_obj = item.get("title", "")
                title = title_obj.get("rendered", "") if isinstance(title_obj, dict) else title_obj
                title = monitor.normalized_text(title or item.get("name", ""))
                url = clean_url(item.get("permalink") or item.get("url") or "")
                if not url or not same_shop_host(url, shop["base"]) or not is_30th(f"{title} {url}"):
                    continue
                links.setdefault(url, title)
                WP_SEARCH_PRODUCTS[url] = item
                if "is_in_stock" in item or "prices" in item:
                    run_monitor.WC_CATALOG[url] = item
                added += 1
            if added:
                print(f"WordPress-REST-Fallback: {added} Produkte")
                return


def discover(shop, known_product_urls=None):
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
        links = BASE_DISCOVER(shop, known_product_urls=known_product_urls)
        if not links and shop.get("allow_empty"):
            reachable, detail = verify_allow_empty_reachable(shop)
            if not reachable:
                raise RuntimeError(f"allow_empty verworfen: kein Discovery-Endpunkt erreichbar ({detail})")
            print(f"Leere Discovery verifiziert erreichbar: {detail}")
        return links

    links = {}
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
        add_predictive_products(shop, links)
        add_shopify_atom(shop, links)
    else:
        add_wp_rest_search(shop, links)

    if not links:
        detail = f"; erster Fehler: {first_error}" if first_error else ""
        raise RuntimeError(f"alle öffentlichen Fallback-Endpunkte blockiert oder leer{detail}")
    return links


def predictive_to_product(shop, url, item, link_title):
    if not isinstance(item, dict):
        return None
    title = monitor.normalized_text(item.get("title") or link_title)
    if not is_30th(f"{title} {url}") or monitor.is_excluded_language(title):
        return None
    if shop["id"] == "tcgdistro" and not monitor.is_english_context(f"{title} {url}"):
        return None
    available = item.get("available")
    if available is None:
        return None
    state = "IN_STOCK" if bool(available) else "OUT_OF_STOCK"
    price = item.get("price") or ""
    return {
        "shop": shop["name"], "shop_id": shop["id"], "title": title,
        "url": url, "state": state, "available": bool(available), "price": str(price),
    }


def inspect_shopify_json(shop, url, link_title):
    handle = handle_from_url(url)
    urls = []
    for base in host_variants(shop["base"]):
        if handle:
            urls.extend([
                urljoin(base, f"/products/{handle}.js"),
                urljoin(base, f"/products/{handle}.json"),
            ])
        urls.extend([url.rstrip("/") + ".js", url.rstrip("/") + ".json"])
    seen = set()
    for endpoint in urls:
        if endpoint in seen:
            continue
        seen.add(endpoint)
        try:
            r = monitor.fetch(endpoint, attempts=1, reader_fallback=False)
            data = r.json()
        except Exception:
            continue
        item = data.get("product") if isinstance(data, dict) and isinstance(data.get("product"), dict) else data
        if not isinstance(item, dict):
            continue
        product = run_monitor.shopify_item_to_product(shop, url, item, link_title)
        if product:
            print(f"Produkt-JSON-Fallback: {url}")
            return product
    return predictive_to_product(shop, url, PREDICTIVE_PRODUCTS.get(url), link_title)


def inspect(shop, url, link_title):
    if shop["id"] not in BLOCKED:
        return BASE_INSPECT(shop, url, link_title)
    first_error = None
    try:
        product = BASE_INSPECT(shop, url, link_title)
        if product:
            return product
    except Exception as exc:
        first_error = exc

    if shop["id"] in {"tcgdistro", "pocketgames"}:
        product = inspect_shopify_json(shop, url, link_title)
    else:
        product = run_monitor.inspect_catchyourcards_fallback(shop, url, link_title)
    if product:
        return product
    if first_error:
        raise first_error
    return None


def process_shop(shop, shop_old, known_product_urls=None):
    LOG_CONTEXT.shop_name = shop["name"]
    try:
        return BASE_PROCESS_SHOP(shop, shop_old, known_product_urls=known_product_urls)
    finally:
        LOG_CONTEXT.shop_name = None


monitor.discover_product_links = discover
monitor.inspect_product = inspect
monitor.process_shop = process_shop


if __name__ == "__main__":
    mode = os.environ.get("MONITOR_MODE", "full").strip().lower()
    if mode == "main":
        monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop["id"] not in BLOCKED]
        print("Monitor-Modus: stabil – 20 Shops, blockierte Shops werden in diesem Lauf übersprungen")
    elif mode == "blocked":
        # Keep one reliable sentinel shop in the reduced run so monitor.main()
        # can persist failure counters even when all three degraded shops fail.
        sentinel_id = "cardsrfun"
        monitor.SHOPS[:] = [
            shop for shop in monitor.SHOPS
            if shop["id"] in BLOCKED or shop["id"] == sentinel_id
        ]
        print("Monitor-Modus: degraded – 3 blockierte Shops + CardsRfun-Sentinel")
    else:
        print("Monitor-Modus: vollständig – alle Shops")
    monitor.main()
