import json
import re
from urllib.parse import quote, urljoin, urlparse

import run_monitor


monitor = run_monitor.monitor
BASE_DISCOVER = monitor.discover_product_links
BASE_INSPECT = monitor.inspect_product
PREDICTIVE_PRODUCTS = {}
WP_SEARCH_PRODUCTS = {}
BLOCKED = {"tcgdistro", "pocketgames", "catchyourcards"}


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


def is_30th(text):
    t = monitor.normalized_text(text).lower()
    return bool(re.search(r"\b30th\b", t) or "30th-anniversary" in t or "30th-celebration" in t)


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
                print(f"{shop['name']}: Predictive-Search-Fallback {added} Produkte")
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
                print(f"{shop['name']}: Atom-Fallback {added} Produkte")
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
                print(f"{shop['name']}: WordPress-REST-Fallback {added} Produkte")
                return


def discover(shop, known_product_urls=None):
    if shop["id"] not in BLOCKED:
        return BASE_DISCOVER(shop, known_product_urls=known_product_urls)
    links = {}
    first_error = None
    try:
        links.update(BASE_DISCOVER(shop, known_product_urls=known_product_urls))
    except Exception as exc:
        first_error = exc

    if shop["id"] in {"tcgdistro", "pocketgames"}:
        add_predictive_products(shop, links)
        add_shopify_atom(shop, links)
    else:
        add_wp_rest_search(shop, links)

    if not links:
        if first_error:
            raise first_error
        raise RuntimeError("Keine öffentlichen Produktendpunkte erreichbar")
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
            print(f"{shop['name']}: Produkt-JSON-Fallback {url}")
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


monitor.discover_product_links = discover
monitor.inspect_product = inspect


if __name__ == "__main__":
    monitor.main()
