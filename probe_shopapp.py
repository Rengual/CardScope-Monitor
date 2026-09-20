import json
import re

import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9,de;q=0.7",
}

MERCHANT_URL = "https://shop.app/m/fkz7c93nvb"
PRODUCTS = [
    ("https://shop.app/products/9637479481603/30th-anniversary-poster-collection", "https://pocketgames.nl/products/30th-anniversary-poster-collection"),
    ("https://shop.app/products/9638609551619/30th-anniversary-ex-box", "https://pocketgames.nl/products/30th-anniversary-ex-box"),
    ("https://shop.app/products/9638605324547/30th-anniversary-elite-trainer-box", "https://pocketgames.nl/products/30th-anniversary-elite-trainer-box"),
    ("https://shop.app/products/9637375934723/30th-anniversary-binder-collection", "https://pocketgames.nl/products/30th-anniversary-binder-collection"),
    ("https://shop.app/products/9638663553283/30th-anniversary-2-pack-blister", "https://pocketgames.nl/products/30th-anniversary-2-pack-blister"),
    ("https://shop.app/products/9638654509315/30th-anniversary-ex-tin", "https://pocketgames.nl/products/30th-anniversary-ex-tin"),
]

MARKERS = {
    "schema_instock": r"schema\.org/(?:InStock|PreOrder)",
    "schema_oos": r"schema\.org/(?:OutOfStock|SoldOut|Discontinued)",
    "available_true": r'\"(?:availableForSale|available)\"\s*:\s*true',
    "available_false": r'\"(?:availableForSale|available)\"\s*:\s*false',
    "add_to_cart": r"add to cart",
    "buy_now": r"buy now",
    "back_in_stock": r"back in stock",
    "sold_out": r"sold out|out of stock|uitverkocht",
}


def fetch(url):
    r = requests.get(url, headers=HEADERS, timeout=(5, 15))
    print(f"GET {url} -> HTTP {r.status_code}, bytes={len(r.content)}")
    r.raise_for_status()
    return r.text


def title_from_html(html):
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    if h1:
        return " ".join(h1.stripped_strings)
    title = soup.find("title")
    return " ".join(title.stripped_strings) if title else ""


def jsonld_availability(html):
    soup = BeautifulSoup(html, "html.parser")
    found = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text() or ""
        try:
            data = json.loads(raw)
        except Exception:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                availability = item.get("availability")
                if availability:
                    found.append(str(availability))
                for value in item.values():
                    if isinstance(value, (dict, list)):
                        stack.append(value)
            elif isinstance(item, list):
                stack.extend(item)
    return sorted(set(found))


def reader_url(url):
    return "https://r.jina.ai/http://" + url.split("://", 1)[-1]


def print_reader_probe(direct_url):
    url = reader_url(direct_url)
    try:
        text = fetch(url)
    except Exception as exc:
        print("JINA ERROR:", exc)
        return
    lower = text.lower()
    print("JINA title marker:", next((line.strip() for line in text.splitlines() if "30th anniversary" in line.lower()), ""))
    print("JINA sold_out:", bool(re.search(r"uitverkocht|sold out|out of stock", lower)))
    print("JINA in_stock:", bool(re.search(r"op voorraad|in stock|add to cart|toevoegen aan winkelwagen", lower)))
    print("JINA bytes:", len(text.encode("utf-8")))


def main():
    print("=== Shop.app PocketGames Probe ===")
    merchant = fetch(MERCHANT_URL)
    print("Merchant 30th occurrences:", merchant.lower().count("30th anniversary"))
    print("Merchant PocketGames occurrences:", merchant.lower().count("pocketgames"))

    for shopapp_url, direct_url in PRODUCTS:
        print("\n---")
        try:
            html = fetch(shopapp_url)
        except Exception as exc:
            print("SHOP.APP ERROR:", exc)
            html = ""
        if html:
            lower = html.lower()
            print("TITLE:", title_from_html(html))
            print("JSONLD availability:", jsonld_availability(html))
            for name, pattern in MARKERS.items():
                print(f"{name}:", bool(re.search(pattern, lower, re.I)))
            price_match = re.search(r"€\s*([0-9]+(?:[.,][0-9]{2})?)|([0-9]+(?:[.,][0-9]{2})?)\s*€", html)
            if price_match:
                print("price_marker:", next((g for g in price_match.groups() if g), ""))
        print_reader_probe(direct_url)


if __name__ == "__main__":
    main()
