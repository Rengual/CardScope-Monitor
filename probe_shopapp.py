import json
import re

import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9,de;q=0.7",
}

PRODUCTS = [
    "https://shop.app/products/9638605324547/30th-anniversary-elite-trainer-box",
    "https://shop.app/products/9637479481603/30th-anniversary-poster-collection",
]
KEY_RE = re.compile(r"avail|stock|invent|purchas|sell|sold|checkout|quantity", re.I)


def fetch(url):
    r = requests.get(url, headers=HEADERS, timeout=(5, 15))
    print(f"GET {url} -> HTTP {r.status_code}, bytes={len(r.content)}")
    r.raise_for_status()
    return r.text


def collect_interesting(obj, path="root", out=None):
    if out is None:
        out = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            child = f"{path}.{key}"
            if KEY_RE.search(str(key)) and isinstance(value, (str, int, float, bool, type(None))):
                text = str(value)
                if len(text) <= 200:
                    out.append((child, text))
            if isinstance(value, (dict, list)):
                collect_interesting(value, child, out)
    elif isinstance(obj, list):
        for i, value in enumerate(obj[:500]):
            if isinstance(value, (dict, list)):
                collect_interesting(value, f"{path}[{i}]", out)
    return out


def parse_json_scripts(html):
    soup = BeautifulSoup(html, "html.parser")
    findings = []
    for idx, script in enumerate(soup.find_all("script")):
        raw = script.string or script.get_text() or ""
        raw = raw.strip()
        if not raw or len(raw) > 2_000_000:
            continue
        candidates = [raw]
        # Some frameworks wrap JSON in an assignment; pull the first object/array.
        if not (raw.startswith("{") or raw.startswith("[")):
            m = re.search(r"([\[{].*[\]}])", raw, re.S)
            if m:
                candidates.append(m.group(1))
        for candidate in candidates:
            try:
                data = json.loads(candidate)
            except Exception:
                continue
            for path, value in collect_interesting(data, f"script[{idx}]"):
                findings.append((path, value))
            break
    return findings


def regex_findings(html):
    patterns = [
        r'"([^"]*(?:available|availability|stock|inventory|purchasable|soldOut|quantity)[^"]*)"\s*:\s*(true|false|null|"[^"]{0,120}"|\d+)',
        r'(availableForSale|isAvailable|isSoldOut|purchasable|quantityAvailable|inventoryQuantity)\\?"?\s*[:=]\s*\\?"?(true|false|null|\d+)',
    ]
    out = []
    for pattern in patterns:
        for m in re.finditer(pattern, html, re.I):
            item = " = ".join(g for g in m.groups() if g is not None)
            if item not in out:
                out.append(item)
            if len(out) >= 80:
                return out
    return out


def main():
    print("=== Shop.app internal availability probe ===")
    for url in PRODUCTS:
        print("\n---", url)
        html = fetch(url)
        soup = BeautifulSoup(html, "html.parser")
        h1 = soup.find("h1")
        print("TITLE:", " ".join(h1.stripped_strings) if h1 else "")
        structured = parse_json_scripts(html)
        dedup = []
        seen = set()
        for path, value in structured:
            signature = (path.split(".")[-1], value)
            if signature in seen:
                continue
            seen.add(signature)
            dedup.append((path, value))
        print("STRUCTURED interesting count:", len(dedup))
        for path, value in dedup[:80]:
            print("DATA", path, "=", value)
        regex = regex_findings(html)
        print("REGEX interesting count:", len(regex))
        for item in regex[:80]:
            print("RAW", item)


if __name__ == "__main__":
    main()
