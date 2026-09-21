import json
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

import monitor_core as monitor


# Compatibility layer for shops that block normal GitHub-hosted HTML requests.
# Everything still runs inside GitHub Actions and only uses public shop endpoints.
ORIGINAL_DISCOVER = monitor.discover_product_links
ORIGINAL_INSPECT = monitor.inspect_product
BLOCKED_SHOP_IDS = {"tcgdistro", "pocketgames", "catchyourcards"}
WC_CATALOG = {}


def clean_url(url):
    return url.split("?", 1)[0].split("#", 1)[0]


def same_host(url, base):
    a = urlparse(url).netloc.lower().removeprefix("www.")
    b = urlparse(base).netloc.lower().removeprefix("www.")
    return a == b


def product_handle(url):
    path = urlparse(url).path.strip("/")
    parts = path.split("/")
    try:
        idx = parts.index("products")
    except ValueError:
        return ""
    return parts[idx + 1] if idx + 1 < len(parts) else ""


def relevant_30th(text):
    t = monitor.normalized_text(text).lower()
    return bool(
        re.search(r"\b30th\b", t)
        or "30th-anniversary" in t
        or "30th-celebration" in t
        or "30th anniversary" in t
        or "30th celebration" in t
    )


def add_html_product_links(links, shop, response, base_url):
    soup = BeautifulSoup(response.text, "html.parser")
    for a in soup.find_all("a", href=True):
        href = a.get("href", "")
        if not any(marker in href.lower() for marker in ("/products/", "/product/", "/product-page/", "/p/")):
            continue
        label = monitor.normalized_text(a.get_text(" ", strip=True))
        context = f"{href} {label}"
        if not relevant_30th(context):
            parent = a.parent
            if parent is not None:
                context += " " + monitor.normalized_text(parent.get_text(" ", strip=True))[:600]
        if not relevant_30th(context):
            continue
        url = clean_url(urljoin(base_url, href))
        if same_host(url, shop["base"]):
            links.setdefault(url, label)


def shopify_item_to_product(shop, url, item, link_title=""):
    if not isinstance(item, dict):
        return None
    title = monitor.normalized_text(item.get("title") or link_title)
    context = f"{title} {url}"
    if not relevant_30th(context):
        return None
    if monitor.is_excluded_language(context):
        return None

    variants = item.get("variants") or []
    if not variants:
        return None

    # TCGDistro labels its English products explicitly. PocketGames' dedicated
    # 30th Anniversary catalog is the English Pokémon release; reject only an
    # explicit contradictory language marker.
    option_names = item.get("options") or []
    english_variants = []
    for variant in variants:
        vtext = monitor.variant_language(variant, option_names)
        if monitor.is_excluded_language(vtext):
            continue
        if monitor.is_english_context(vtext):
            english_variants.append(variant)

    if not english_variants:
        if shop["id"] == "tcgdistro" and not monitor.is_english_context(context):
            return None
        english_variants = [v for v in variants if not monitor.is_excluded_language(monitor.variant_language(v, option_names))]
    if not english_variants:
        return None

    available = [v for v in english_variants if v.get("available") is True]
    lower = title.lower()
    preorder = any(marker in lower for marker in monitor.PREORDER_MARKERS)
    state = "IN_STOCK" if available else ("PREORDER" if preorder else "OUT_OF_STOCK")

    variant_text = " ".join(monitor.variant_language(v, option_names) for v in available).lower()
    if available and any(marker in variant_text for marker in monitor.LOW_STOCK_MARKERS):
        state = "LOW_STOCK"

    price = ""
    for variant in english_variants:
        if variant.get("price") is not None:
            price = str(variant["price"])
            break

    return {
        "shop": shop["name"],
        "shop_id": shop["id"],
        "title": title or link_title,
        "url": url,
        "state": state,
        "available": state in {"IN_STOCK", "LOW_STOCK"},
        "price": price,
    }


def load_shopify_catalog(shop, links):
    if shop["id"] == "pocketgames":
        paths = [
            "/collections/pre-orders/products.json?limit=250",
            "/collections/all/products.json?limit=250",
            "/products.json?limit=250",
        ]
    elif shop["id"] == "tcgdistro":
        paths = [
            "/de/collections/pokemon-etb/products.json?limit=250",
            "/collections/pokemon-etb/products.json?limit=250",
            "/products.json?limit=250",
        ]
    else:
        return

    for path in paths:
        try:
            response = monitor.fetch(urljoin(shop["base"], path), attempts=1, reader_fallback=False)
            data = response.json()
        except Exception:
            continue
        products = data.get("products", []) if isinstance(data, dict) else []
        added = 0
        for item in products:
            title = monitor.normalized_text(item.get("title", ""))
            handle = monitor.normalized_text(item.get("handle", ""))
            if not handle or not relevant_30th(f"{title} {handle}"):
                continue
            url = clean_url(urljoin(shop["base"], f"/products/{handle}"))
            links.setdefault(url, title)
            monitor.CATALOG_PRODUCTS[url] = item
            added += 1
        if added:
            print(f"{shop['name']}: Shopify-Katalog-Fallback {added} Produkte")
            return


def load_catchyourcards_store_api(shop, links):
    endpoints = [
        "/wp-json/wc/store/v1/products?search=30th&per_page=100",
        "/wp-json/wc/store/v1/products?search=Celebration&per_page=100",
    ]
    for path in endpoints:
        try:
            response = monitor.fetch(urljoin(shop["base"], path), attempts=1, reader_fallback=False)
            data = response.json()
        except Exception:
            continue
        if not isinstance(data, list):
            continue
        added = 0
        for item in data:
            title = monitor.normalized_text(item.get("name", ""))
            url = clean_url(item.get("permalink") or "")
            if not url or not same_host(url, shop["base"]) or not relevant_30th(f"{title} {url}"):
                continue
            links.setdefault(url, title)
            WC_CATALOG[url] = item
            added += 1
        if added:
            print(f"{shop['name']}: WooCommerce-API-Fallback {added} Produkte")
            return


def discover_with_platform_fallback(shop, known_product_urls=None):
    if shop["id"] not in BLOCKED_SHOP_IDS:
        return ORIGINAL_DISCOVER(shop, known_product_urls=known_product_urls)

    links = {}
    first_error = None
    try:
        links.update(ORIGINAL_DISCOVER(shop, known_product_urls=known_product_urls))
    except Exception as exc:
        first_error = exc

    # Always prime structured catalog data on the blocked Shopify stores. This
    # is useful even when ordinary discovery found URLs but product HTML is WAF-blocked.
    if shop["id"] in {"tcgdistro", "pocketgames"}:
        load_shopify_catalog(shop, links)

    if shop["id"] == "pocketgames":
        for path in ("/collections/all", "/collections/all-products", "/"):
            try:
                response = monitor.fetch(urljoin(shop["base"], path), attempts=1, reader_fallback=False)
                add_html_product_links(links, shop, response, urljoin(shop["base"], path))
                if links:
                    break
            except Exception:
                continue

    elif shop["id"] == "catchyourcards":
        load_catchyourcards_store_api(shop, links)
        for path in ("/30th-celebration/", "/categorie/pokemon/speciale-boxen/", "/winkel/page/13/"):
            try:
                response = monitor.fetch(urljoin(shop["base"], path), attempts=1, reader_fallback=False)
                add_html_product_links(links, shop, response, urljoin(shop["base"], path))
                if links:
                    break
            except Exception:
                continue

    elif shop["id"] == "tcgdistro":
        # Keep the confirmed URLs available for direct Shopify .js probing even
        # when every collection/catalog HTML endpoint returns HTTP 423.
        for path in shop.get("fallback_product_urls", []):
            links.setdefault(clean_url(urljoin(shop["base"], path)), "")

    if not links:
        if first_error:
            raise first_error
        raise RuntimeError("Keine Produktlinks über Plattform-Fallback gefunden")
    return links


def find_shopify_catalog_item(url):
    item = monitor.CATALOG_PRODUCTS.get(url)
    if isinstance(item, dict):
        return item
    handle = product_handle(url)
    if not handle:
        return None
    for catalog_url, candidate in monitor.CATALOG_PRODUCTS.items():
        if product_handle(catalog_url) == handle and isinstance(candidate, dict):
            return candidate
    return None


def inspect_shopify_fallback(shop, url, link_title):
    item = find_shopify_catalog_item(url)
    if item:
        product = shopify_item_to_product(shop, url, item, link_title)
        if product:
            return product

    handle = product_handle(url)
    candidates = [url]
    if handle:
        canonical = clean_url(urljoin(shop["base"], f"/products/{handle}"))
        if canonical not in candidates:
            candidates.append(canonical)

    last_error = None
    for product_url in candidates:
        try:
            response = monitor.fetch(product_url.rstrip("/") + ".js", attempts=1, reader_fallback=False)
            item = response.json()
            if not isinstance(item, dict):
                continue
            monitor.CATALOG_PRODUCTS[url] = item
            product = shopify_item_to_product(shop, url, item, link_title)
            if product:
                print(f"{shop['name']}: .js-Fallback {url}")
                return product
        except Exception as exc:
            last_error = exc
    if last_error:
        raise last_error
    return None


def inspect_catchyourcards_fallback(shop, url, link_title):
    item = WC_CATALOG.get(url)
    if not isinstance(item, dict):
        return None
    title = monitor.normalized_text(item.get("name") or link_title)
    if not relevant_30th(f"{title} {url}") or monitor.is_excluded_language(title):
        return None

    description = monitor.normalized_text(
        BeautifulSoup(str(item.get("description") or item.get("short_description") or ""), "html.parser").get_text(" ", strip=True)
    )
    lower = f"{title} {description}".lower()
    in_stock = item.get("is_in_stock") is True
    purchasable = item.get("is_purchasable") is not False
    if in_stock and purchasable:
        state = "IN_STOCK"
    elif any(marker in lower for marker in monitor.COMING_SOON_MARKERS) or "binnenkort" in lower:
        state = "COMING_SOON"
    elif any(marker in lower for marker in monitor.PREORDER_MARKERS) or "pre-order" in lower:
        state = "PREORDER"
    else:
        state = "OUT_OF_STOCK"

    prices = item.get("prices") or {}
    price = str(prices.get("price") or "")
    return {
        "shop": shop["name"],
        "shop_id": shop["id"],
        "title": title,
        "url": url,
        "state": state,
        "available": state in {"IN_STOCK", "LOW_STOCK"},
        "price": price,
    }


def inspect_with_platform_fallback(shop, url, link_title):
    if shop["id"] not in BLOCKED_SHOP_IDS:
        return ORIGINAL_INSPECT(shop, url, link_title)

    first_error = None
    try:
        product = ORIGINAL_INSPECT(shop, url, link_title)
        if product:
            return product
    except Exception as exc:
        first_error = exc

    try:
        if shop["id"] in {"tcgdistro", "pocketgames"}:
            product = inspect_shopify_fallback(shop, url, link_title)
        else:
            product = inspect_catchyourcards_fallback(shop, url, link_title)
        if product:
            return product
    except Exception as exc:
        if first_error is None:
            first_error = exc

    if first_error:
        raise first_error
    return None


# CatchYourCards has a dedicated, current 30th landing page. Keep the original
# shop entry but prefer the direct campaign page for ordinary discovery.
for shop in monitor.SHOPS:
    if shop["id"] == "catchyourcards":
        shop["discovery"] = "/30th-celebration/"
    elif shop["id"] == "pocketgames":
        shop.setdefault("fallback_product_urls", []).extend([
            "/products/30th-anniversary-elite-trainer-box",
            "/products/30th-anniversary-binder-collection",
            "/products/30th-anniversary-poster-collection",
            "/products/30th-anniversary-ex-box",
            "/products/30th-anniversary-ex-tin",
            "/products/30th-anniversary-2-pack-blister",
        ])

monitor.discover_product_links = discover_with_platform_fallback
monitor.inspect_product = inspect_with_platform_fallback


if __name__ == "__main__":
    monitor.main()
