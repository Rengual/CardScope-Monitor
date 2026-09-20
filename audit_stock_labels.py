import json
import re
from collections import defaultdict

from bs4 import BeautifulSoup

import run_monitor_v2


monitor = run_monitor_v2.monitor

EXTRA_TERMS = [
    "sofort verfügbar",
    "sofort lieferbar",
    "momentan nicht verfügbar",
    "aktuell nicht auf lager",
    "derzeit nicht auf lager",
    "knapper lagerbestand",
    "begrenzter vorrat",
    "wenig auf lager",
    "bestellbar / lieferbar",
    "online verfügbar",
    "ausverkauft",
    "sold out",
    "out of stock",
    "uitverkocht",
    "niet op voorraad",
    "op voorraad",
    "in stock",
    "available",
    "pre-order",
    "preorder",
    "vorbestell",
    "coming soon",
    "verfügbar ab",
    "zum lieferalarm",
]


def jsonld_availability(soup):
    values = []
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text() or ""
        try:
            data = json.loads(raw)
        except Exception:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                if item.get("availability"):
                    values.append(str(item["availability"]))
                for value in item.values():
                    if isinstance(value, (dict, list)):
                        stack.append(value)
            elif isinstance(item, list):
                stack.extend(item)
    return sorted(set(values))


def pick_samples(status):
    grouped = defaultdict(list)
    for url, product in status.get("products", {}).items():
        if not isinstance(product, dict):
            continue
        if not any(marker in url for marker in ("/products/", "/product/", "/product-page/", "/p/")):
            continue
        grouped[product.get("shop_id", "")].append((url, product))

    selected = []
    for shop in monitor.SHOPS:
        items = grouped.get(shop["id"], [])
        if not items:
            continue
        good = next((x for x in items if x[1].get("state") in {"IN_STOCK", "LOW_STOCK"}), None)
        bad = next((x for x in items if x[1].get("state") in {"OUT_OF_STOCK", "PREORDER", "COMING_SOON", "UNKNOWN"}), None)
        seen = set()
        for sample in (good, bad):
            if sample and sample[0] not in seen:
                selected.append((shop, sample[0], sample[1]))
                seen.add(sample[0])
    return selected


def matched_terms(text):
    lower = monitor.normalized_text(text).lower()
    found = []
    for term in EXTRA_TERMS:
        if term in lower and term not in found:
            found.append(term)
    return found


def interesting_controls(soup):
    texts = []
    for node in soup.find_all(["button", "a", "span", "div"]):
        text = monitor.normalized_text(node.get_text(" ", strip=True))
        if not text or len(text) > 160:
            continue
        lower = text.lower()
        if any(term in lower for term in (
            "warenkorb", "cart", "stock", "lager", "verfüg", "liefer", "voorraad",
            "sold", "ausverkauft", "pre-order", "preorder", "vorbestell", "coming soon",
            "beschikbaar", "uitverkocht",
        )):
            if text not in texts:
                texts.append(text)
        if len(texts) >= 12:
            break
    return texts


def main():
    status = monitor.load_status()
    samples = pick_samples(status)
    print(f"=== STOCK LABEL AUDIT: {len(samples)} samples ===")
    for shop, url, stored in samples:
        print("\n===", shop["name"], "===")
        print("URL:", url)
        print("STORED:", stored.get("state"), "|", stored.get("title", ""))
        try:
            response = monitor.fetch(url, attempts=1, reader_fallback=False)
        except Exception as exc:
            print("FETCH_ERROR:", exc)
            continue
        soup = BeautifulSoup(response.text, "html.parser")
        detail = monitor.product_detail_text(soup)
        print("TEXT_STATE:", monitor.availability_from_text(detail))
        print("MATCHED_TERMS:", matched_terms(detail))
        print("JSONLD:", jsonld_availability(soup))
        controls = interesting_controls(soup)
        for control in controls:
            print("CONTROL:", control)
        try:
            variant = monitor.shopify_variant_state(url, response.text, soup, shop)
        except Exception as exc:
            variant = f"ERROR {exc}"
        print("VARIANT_STATE:", variant)


if __name__ == "__main__":
    main()
