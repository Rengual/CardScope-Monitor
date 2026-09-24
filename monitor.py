"""Clean baseline monitor.

One run, one direct request path, all configured shops, sequential execution.
No fallback proxies, relay fetches, retry workers, blocked-shop workers, or
parallel request pools. This is intentionally boring so failures are measurable.
"""

import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

import product_catalog
from retailer_catalog import CORE_SHOPS, ALL_PROSPECTS

STATUS_FILE = Path("status.json")
HEALTH_FILE = Path("monitor_health.json")
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9,de;q=0.7",
}
TIMEOUT = (5, 15)

# Verified current discovery routes for shops whose catalog URL is stale.
# Keep this short: one direct URL per shop, no fallback chain.
DISCOVERY_OVERRIDES = {
    "imperialcards": "/collections/all",
    "sealedcardzz": "/collections/pokemon-elite-trainer-boxen",
    "kingbreaktcg": "/collections/pokemon-displays-eng",
    "playingcards": "/pokemon.html?serie=1300",
    "nettoonline": "/pokemon-tcg-30th-anniversary-celebration-elite-trainer-box-englisch/p-3203254000",
    "kaufland": "/product/573179383/",
    "poketcgcenter": "/shop/pokemon-tcg/pokemon-tcg-30th-celebration-ultra-premium-collection-day-night/",
}

# Shops deliberately removed from the active monitor because the storefront is
# not usable/reachable for normal customers or Railway, does not sell relevant
# Pokémon TCG products, or is not an approved purchase source for this monitor.
# Keep this explicit so old catalog data cannot silently re-activate the shop.
INACTIVE_SHOP_IDS = {"cherrytcg", "evocards", "fantasywelt", "lootcave", "spielwarenkroemer"}


def _all_shops():
    shops = {}
    for source in (CORE_SHOPS, ALL_PROSPECTS):
        for raw in source:
            shop = dict(raw)
            if shop.get("id") in INACTIVE_SHOP_IDS:
                continue
            if shop["id"] in DISCOVERY_OVERRIDES:
                shop["discovery"] = DISCOVERY_OVERRIDES[shop["id"]]
            # Baseline means exactly one configured discovery URL per shop.
            shop.pop("fallback_discoveries", None)
            shop.pop("fallback_product_urls", None)
            shop.pop("reader_fallback", None)
            shop.pop("max_workers", None)
            shop.pop("prospect_discoveries", None)
            shops[shop["id"]] = shop
    return list(shops.values())


SHOPS = _all_shops()


def load_status():
    try:
        data = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"products": {}, "shops": {}}
    except Exception:
        return {"products": {}, "shops": {}}


def save_status(status):
    STATUS_FILE.write_text(json.dumps(status, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def fetch(url):
    started = time.monotonic()
    response = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
    elapsed_ms = int((time.monotonic() - started) * 1000)
    response.raise_for_status()
    if not response.text.strip():
        raise RuntimeError("empty response")
    return response, elapsed_ms


def _clean_url(url):
    return str(url or "").split("#", 1)[0].split("?", 1)[0]


def _looks_30th(text):
    text = str(text or "").lower()
    return bool(re.search(r"\b30th\b|30th[- ](?:celebration|anniversary)|30\.?\s*(?:jahre|years)", text))


def _looks_target(text):
    text = str(text or "").lower()
    return bool(re.search(r"ultra[- ]?premium|\bupc\b|elite trainer box|\betb\b|top[- ]trainer[- ]box|pokemon center.*(?:etb|elite trainer)", text))


def _page_title(soup):
    h1 = soup.find("h1")
    if h1:
        text = " ".join(h1.stripped_strings).strip()
        if text:
            return text
    title = soup.find("title")
    return " ".join(title.stripped_strings).strip() if title else ""


def _anchor_context(a, absolute):
    parts = [" ".join(a.stripped_strings), a.get("title", ""), a.get("aria-label", "")]
    for img in a.find_all("img"):
        parts.append(img.get("alt", ""))
    parts.append(absolute)
    return " ".join(str(part or "") for part in parts).strip()


def discover(shop):
    url = urljoin(shop["base"], shop["discovery"])
    response, elapsed_ms = fetch(url)
    soup = BeautifulSoup(response.text, "html.parser")
    found = {}
    base_host = urlparse(shop["base"]).netloc.lower().removeprefix("www.")

    # A configured primary source may itself be the product detail page.
    current_title = _page_title(soup)
    current_context = f"{current_title} {response.url}"
    if _looks_30th(current_context) and _looks_target(current_context):
        found[_clean_url(response.url)] = current_title

    for a in soup.find_all("a", href=True):
        href = a.get("href", "")
        absolute = urljoin(response.url, href)
        host = urlparse(absolute).netloc.lower().removeprefix("www.")
        if host != base_host:
            continue
        context = _anchor_context(a, absolute)
        if not _looks_30th(context) or not _looks_target(context):
            continue
        clean = _clean_url(absolute)
        title = " ".join(a.stripped_strings).strip() or a.get("aria-label", "") or a.get("title", "")
        found.setdefault(clean, title)

    return found, response.status_code, elapsed_ms, response.url


def _availability(text):
    t = str(text or "").lower()
    if any(x in t for x in ("sold out", "out of stock", "ausverkauft", "nicht verfügbar", "niet op voorraad")):
        return "OUT_OF_STOCK"
    if any(x in t for x in ("pre-order", "preorder", "pre order", "vorbestell", "preventa")):
        return "PREORDER"
    if any(x in t for x in ("add to cart", "in den warenkorb", "auf lager", "in stock", "available")):
        return "IN_STOCK"
    return "UNKNOWN"


def _normalize_price(value):
    text = str(value or "").strip().replace("\u00a0", " ")
    if not text:
        return ""
    match = re.search(r"(?<!\d)(\d{1,5}(?:[.,]\d{1,2})?)(?!\d)", text)
    if not match:
        return ""
    raw = match.group(1).replace(",", ".")
    try:
        number = float(raw)
    except ValueError:
        return ""
    if number <= 0 or number > 10000:
        return ""
    return f"{number:.2f}"


def _json_ld_objects(soup):
    objects = []
    for script in soup.find_all("script", attrs={"type": re.compile(r"application/ld\+json", re.I)}):
        raw = script.string or script.get_text(" ", strip=True)
        if not raw:
            continue
        try:
            objects.append(json.loads(raw))
        except Exception:
            continue
    return objects


def _price_from_json_ld(value):
    if isinstance(value, list):
        for item in value:
            price = _price_from_json_ld(item)
            if price:
                return price
        return ""
    if not isinstance(value, dict):
        return ""

    offers = value.get("offers")
    if isinstance(offers, (dict, list)):
        price = _price_from_json_ld(offers)
        if price:
            return price

    for key in ("price", "lowPrice"):
        if value.get(key) is not None:
            price = _normalize_price(value.get(key))
            if price:
                return price

    for key in ("@graph", "mainEntity", "itemListElement"):
        if key in value:
            price = _price_from_json_ld(value[key])
            if price:
                return price
    return ""


def _is_unpriced_coming_soon(page_text):
    text = str(page_text or "").lower()
    return any(marker in text for marker in (
        "pre-order soon", "preorder soon", "pre order soon",
        "available soon", "coming soon", "bald erhältlich", "bald erhaltlich",
    ))


def _extract_price(soup, html, page_text):
    # First accept only product-level structured price sources. These are much
    # safer than generic visible prices elsewhere on the page.
    for attrs in (
        {"property": "product:price:amount"},
        {"property": "og:price:amount"},
        {"itemprop": "price"},
    ):
        node = soup.find(attrs=attrs)
        if node:
            value = node.get("content") or node.get("value") or node.get_text(" ", strip=True)
            price = _normalize_price(value)
            if price:
                return price

    for obj in _json_ld_objects(soup):
        price = _price_from_json_ld(obj)
        if price:
            return price

    # A coming-soon placeholder often has price 0/no price while the same page
    # still contains recommendations with real prices. Never borrow one of
    # those unrelated prices for the monitored product.
    if _is_unpriced_coming_soon(page_text):
        return ""

    for key in ("priceAmount", "price"):
        match = re.search(rf'"{key}"\s*:\s*"?(\d{{1,5}}[.,]\d{{1,2}})', html, re.I)
        if match:
            price = _normalize_price(match.group(1))
            if price:
                return price

    for node in soup.find_all(attrs={"class": re.compile(r"price|preis|amount", re.I)}, limit=30):
        text = node.get_text(" ", strip=True)
        match = re.search(r"(?:€|EUR)\s*([0-9]{1,5}[.,][0-9]{1,2})|([0-9]{1,5}[.,][0-9]{1,2})\s*(?:€|EUR)", text, re.I)
        if match:
            return _normalize_price(match.group(1) or match.group(2))

    match = re.search(r"(?:€|EUR)\s*([0-9]{1,5}[.,][0-9]{1,2})|([0-9]{1,5}[.,][0-9]{1,2})\s*(?:€|EUR)", page_text, re.I)
    return _normalize_price((match.group(1) or match.group(2)) if match else "")


def inspect_product(shop, url, link_title):
    response, elapsed_ms = fetch(url)
    soup = BeautifulSoup(response.text, "html.parser")
    h1 = soup.find("h1")
    title = " ".join(h1.stripped_strings) if h1 else link_title
    page_text = " ".join(soup.stripped_strings)
    if not _looks_30th(f"{title} {url}") or not _looks_target(f"{title} {url}"):
        return None, elapsed_ms
    if not product_catalog.candidate_allowed(title, url=url, page_text=page_text):
        return None, elapsed_ms
    product = {
        "shop_id": shop["id"],
        "shop": shop["name"],
        "title": title or link_title or url,
        "url": _clean_url(url),
        "state": _availability(page_text),
        "price": _extract_price(soup, response.text, page_text),
        "last_checked": int(time.time()),
    }
    enriched = product_catalog.enrich_product(product)
    return enriched, elapsed_ms


def send_ntfy(title, message, click_url=None):
    if not NTFY_TOPIC:
        return
    headers = {"Title": title, "Priority": "urgent"}
    if click_url:
        headers["Click"] = click_url
    requests.post(f"https://ntfy.sh/{NTFY_TOPIC}", data=message.encode("utf-8"), headers=headers, timeout=10).raise_for_status()


def _comparable_price(value):
    text = str(value or "").strip().replace(",", ".")
    if not text:
        return ""
    try:
        return f"{float(text):.2f}"
    except ValueError:
        return text


def notify_changes(old_products, current_products):
    """Send at most one ntfy message per changed listing per run."""
    if not NTFY_TOPIC or not isinstance(current_products, dict):
        return

    # A completely empty previous state is a bootstrap, not 100+ new alerts.
    allow_new_listing_alerts = bool(old_products)
    sent = 0

    for url, product in current_products.items():
        if not isinstance(product, dict):
            continue
        old = old_products.get(url) if isinstance(old_products, dict) else None
        changes = []
        new_price = _comparable_price(product.get("price"))
        new_state = str(product.get("state") or "UNKNOWN")

        if not isinstance(old, dict):
            if not allow_new_listing_alerts:
                continue
            changes.append("Neues Listing")
        else:
            old_price = _comparable_price(old.get("price"))
            old_state = str(old.get("state") or "UNKNOWN")

            if new_price and new_price != old_price:
                if old_price:
                    changes.append(f"Preis: {old_price} EUR -> {new_price} EUR")
                else:
                    changes.append(f"Preis entdeckt: {new_price} EUR")

            if new_state in {"IN_STOCK", "PREORDER"} and new_state != old_state:
                label = "Jetzt verfügbar" if new_state == "IN_STOCK" else "Jetzt vorbestellbar"
                changes.append(label)

        if not changes:
            continue

        shop = str(product.get("shop") or product.get("shop_id") or "Shop")
        product_title = str(product.get("title") or "Pokémon 30th Produkt")
        details = " | ".join(changes)
        message = f"{shop}\n{product_title}\n{details}"
        if new_price and not any(change.startswith("Preis") for change in changes):
            message += f"\nPreis: {new_price} EUR"

        try:
            send_ntfy("Pokemon 30th Monitor", message, click_url=product.get("url") or url)
            sent += 1
        except Exception as exc:
            print(f"NTFY FEHLER | {shop} | {exc}", flush=True)

    if sent:
        print(f"NTFY: {sent} Benachrichtigung(en) gesendet", flush=True)


def process_shop(shop, old_shop, known_urls):
    started = time.monotonic()
    detail_ms = 0
    try:
        links, http_status, discovery_ms, final_url = discover(shop)
        for url in known_urls:
            if urlparse(url).netloc.lower().removeprefix("www.") == urlparse(shop["base"]).netloc.lower().removeprefix("www."):
                links.setdefault(_clean_url(url), "")

        products = {}
        product_errors = []
        for url, link_title in links.items():
            try:
                product, elapsed = inspect_product(shop, url, link_title)
                detail_ms += elapsed
                if product:
                    products[product["url"]] = product
            except Exception as exc:
                product_errors.append(f"{url}: {exc}")

        elapsed_ms = int((time.monotonic() - started) * 1000)
        status = {
            "name": shop["name"], "ok": True, "failures": 0,
            "last_success": int(time.time()), "product_count": len(products),
            "http_status": http_status, "discovery_url": final_url,
            "discovery_ms": discovery_ms, "detail_ms": detail_ms,
            "duration_ms": elapsed_ms, "product_errors": product_errors,
        }
        print(f"[{shop['name']}] OK HTTP {http_status} | links={len(links)} products={len(products)} | {elapsed_ms/1000:.2f}s", flush=True)
        return products, status
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - started) * 1000)
        failures = int((old_shop or {}).get("failures", 0)) + 1
        status = {
            "name": shop["name"], "ok": False, "failures": failures,
            "last_error": str(exc), "last_failure": int(time.time()),
            "product_count": int((old_shop or {}).get("product_count", 0)),
            "duration_ms": elapsed_ms,
        }
        print(f"[{shop['name']}] FEHLER | {exc} | {elapsed_ms/1000:.2f}s", flush=True)
        return {}, status


def main():
    status = load_status()
    old_products = status.get("products", {}) if isinstance(status.get("products"), dict) else {}
    old_shops = status.get("shops", {}) if isinstance(status.get("shops"), dict) else {}
    new_products = {}
    new_shops = {}

    print(f"BASELINE START: {len(SHOPS)} Shops | sequenziell | keine Fallbacks | keine Worker | keine Retries", flush=True)
    run_started = time.monotonic()

    for index, shop in enumerate(SHOPS, 1):
        known = [url for url, p in old_products.items() if isinstance(p, dict) and p.get("shop_id") == shop["id"]]
        print(f"\n[{index}/{len(SHOPS)}] {shop['name']}", flush=True)
        products, shop_status = process_shop(shop, old_shops.get(shop["id"], {}), known)
        new_shops[shop["id"]] = shop_status
        if shop_status.get("ok"):
            new_products.update(products)
        else:
            for url, product in old_products.items():
                if isinstance(product, dict) and product.get("shop_id") == shop["id"]:
                    new_products[url] = product

    status["shops"] = new_shops
    status["products"] = new_products
    enriched, _ = product_catalog.enrich_status(status)
    notify_changes(old_products, enriched.get("products", {}))
    save_status(enriched)

    ok = sum(1 for s in new_shops.values() if s.get("ok"))
    failed = len(SHOPS) - ok
    health = {
        "health": "OK" if failed == 0 else "DEGRADED",
        "mode": "baseline",
        "total_shops": len(SHOPS),
        "successful_shops": ok,
        "failed_shops": failed,
        "products": len(enriched.get("products", {})),
        "duration_ms": int((time.monotonic() - run_started) * 1000),
        "failed": [
            {"id": sid, "name": s.get("name"), "error": s.get("last_error", "")}
            for sid, s in new_shops.items() if not s.get("ok")
        ],
        "shop_timings_ms": {sid: s.get("duration_ms", 0) for sid, s in new_shops.items()},
    }
    HEALTH_FILE.write_text(json.dumps(health, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"BASELINE ENDE: {ok}/{len(SHOPS)} OK | {failed} Fehler | {health['duration_ms']/1000:.1f}s", flush=True)


if __name__ == "__main__":
    main()
