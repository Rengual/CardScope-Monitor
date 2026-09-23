"""Clean baseline monitor.

One run, all configured shops, sequential execution. No proxy fallbacks,
relay fetches, retry workers, blocked-shop workers, or parallel request pools.
A very small set of shops may use one curated official fallback URL.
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
REQUEST_GAP_SECONDS = float(os.environ.get("MONITOR_REQUEST_GAP_SECONDS", "0.9"))
RATE_LIMIT_COOLDOWN_SECONDS = float(os.environ.get("MONITOR_429_COOLDOWN_SECONDS", "20"))
_last_request_at = 0.0

# Verified current primary routes for shops whose catalog URL is stale.
BASE_OVERRIDES = {
    "cherrytcg": "https://cherrytcg.com",
}

DISCOVERY_OVERRIDES = {
    "imperialcards": "/collections/all",
    "sealedcardzz": "/collections/pokemon-elite-trainer-boxen",
    "kingbreaktcg": "/collections/pokemon-displays-eng",
    "playingcards": "/pokemon-sammelkartenspiel-top-trainer-box-30-jahre-englisch.html",
    "cherrytcg": "/collections/pokemon",
    "nettoonline": "/pokemon-tcg-30th-anniversary-celebration-elite-trainer-box-englisch/p-3203254000",
    "kaufland": "/product/573179383/",
}

# Exactly one curated, official fallback for a few known hard failures.
# 429 never uses a fallback: that would only increase request pressure.
FALLBACK_OVERRIDES = {
    "cherrytcg": "/",
    "playingcards": "/pokemon.html",
    "fantasywelt": "/Sitemap",
    "lootcave": "/sitemap.xml",
    "galeria": "/sitemap.xml",
}


def _all_shops():
    shops = {}
    for source in (CORE_SHOPS, ALL_PROSPECTS):
        for raw in source:
            shop = dict(raw)
            if shop["id"] in BASE_OVERRIDES:
                shop["base"] = BASE_OVERRIDES[shop["id"]]
            if shop["id"] in DISCOVERY_OVERRIDES:
                shop["discovery"] = DISCOVERY_OVERRIDES[shop["id"]]
            # Ignore all legacy fallback/worker configuration. Only the small
            # curated map above is allowed in this baseline.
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
    global _last_request_at
    now = time.monotonic()
    wait = REQUEST_GAP_SECONDS - (now - _last_request_at)
    if wait > 0:
        time.sleep(wait)

    started = time.monotonic()
    try:
        response = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
    finally:
        _last_request_at = time.monotonic()

    elapsed_ms = int((_last_request_at - started) * 1000)
    if response.status_code == 429:
        print(f"[RATE LIMIT] 429 von {url} -> {RATE_LIMIT_COOLDOWN_SECONDS:.0f}s Pause, kein Retry", flush=True)
        time.sleep(RATE_LIMIT_COOLDOWN_SECONDS)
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


def _discover_url(shop, url):
    response, elapsed_ms = fetch(url)
    soup = BeautifulSoup(response.text, "html.parser")
    found = {}
    base_host = urlparse(shop["base"]).netloc.lower().removeprefix("www.")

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


def discover(shop):
    primary_url = urljoin(shop["base"], shop["discovery"])
    try:
        found, status, elapsed_ms, final_url = _discover_url(shop, primary_url)
        return found, status, elapsed_ms, final_url, False
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else None
        # Never add more pressure when a site tells us to slow down.
        if status == 429:
            raise
        fallback = FALLBACK_OVERRIDES.get(shop["id"])
        if not fallback or status not in {403, 423, 424, 404}:
            raise
    except (requests.exceptions.SSLError, requests.exceptions.ConnectionError):
        fallback = FALLBACK_OVERRIDES.get(shop["id"])
        if not fallback:
            raise

    fallback_url = urljoin(shop["base"], fallback)
    print(f"[{shop['name']}] offizieller Fallback -> {fallback_url}", flush=True)
    found, status, elapsed_ms, final_url = _discover_url(shop, fallback_url)
    return found, status, elapsed_ms, final_url, True


def _availability(text):
    t = str(text or "").lower()
    if any(x in t for x in ("sold out", "out of stock", "ausverkauft", "nicht verfügbar", "niet op voorraad")):
        return "OUT_OF_STOCK"
    if any(x in t for x in ("pre-order", "preorder", "pre order", "vorbestell", "preventa")):
        return "PREORDER"
    if any(x in t for x in ("add to cart", "in den warenkorb", "auf lager", "in stock", "available")):
        return "IN_STOCK"
    return "UNKNOWN"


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
        "last_checked": int(time.time()),
    }
    return product_catalog.enrich_product(product), elapsed_ms


def send_ntfy(title, message, click_url=None):
    if not NTFY_TOPIC:
        return
    headers = {"Title": title, "Priority": "urgent"}
    if click_url:
        headers["Click"] = click_url
    requests.post(f"https://ntfy.sh/{NTFY_TOPIC}", data=message.encode("utf-8"), headers=headers, timeout=10).raise_for_status()


def process_shop(shop, old_shop, known_urls):
    started = time.monotonic()
    detail_ms = 0
    try:
        links, http_status, discovery_ms, final_url, used_fallback = discover(shop)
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
            "used_fallback": used_fallback,
            "discovery_ms": discovery_ms, "detail_ms": detail_ms,
            "duration_ms": elapsed_ms, "product_errors": product_errors,
        }
        suffix = " | FALLBACK" if used_fallback else ""
        print(f"[{shop['name']}] OK HTTP {http_status} | links={len(links)} products={len(products)} | {elapsed_ms/1000:.2f}s{suffix}", flush=True)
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

    print(
        f"BASELINE START: {len(SHOPS)} Shops | sequenziell | {REQUEST_GAP_SECONDS:.1f}s Pacing | "
        "gezielte offizielle Fallbacks | keine Worker | keine Retries",
        flush=True,
    )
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
    save_status(enriched)

    ok = sum(1 for s in new_shops.values() if s.get("ok"))
    failed = len(SHOPS) - ok
    health = {
        "health": "OK" if failed == 0 else "DEGRADED",
        "mode": "baseline",
        "request_gap_seconds": REQUEST_GAP_SECONDS,
        "total_shops": len(SHOPS),
        "successful_shops": ok,
        "failed_shops": failed,
        "products": len(enriched.get("products", {})),
        "duration_ms": int((time.monotonic() - run_started) * 1000),
        "fallback_shops": [sid for sid, s in new_shops.items() if s.get("used_fallback")],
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
