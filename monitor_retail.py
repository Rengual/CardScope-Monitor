import os
import re
from urllib.parse import urljoin, urlparse

import german_prospects
import monitor_fallbacks as fallbacks
from retailer_catalog import ALL_PROSPECTS, DIRECT_SEEDS


monitor = fallbacks.monitor
BLOCKED = set(fallbacks.BLOCKED)

# Merge the historical German list with the single consolidated retailer catalog.
# Later catalog definitions intentionally override older definitions with the same ID.
prospects_by_id = {shop["id"]: dict(shop) for shop in german_prospects.PROSPECTS}
for catalog_shop in ALL_PROSPECTS:
    shop = dict(catalog_shop)
    seeds = DIRECT_SEEDS.get(shop["id"], [])
    if seeds:
        shop["direct_seeds"] = list(seeds)
    prospects_by_id[shop["id"]] = shop

german_prospects.PROSPECTS[:] = list(prospects_by_id.values())
german_prospects.PROSPECT_IDS.clear()
german_prospects.PROSPECT_IDS.update(prospects_by_id)
PROSPECT_IDS = german_prospects.install(monitor)

# Confirmed GitHub-runner problem shops. They are retried every 30 minutes
# instead of slowing down every five-minute scan. Müller is intentionally not
# here: its direct pages return 403 from GitHub, but the public reader fallback
# is confirmed to work for both category and product pages.
DEGRADED_PROSPECT_IDS = {
    "traderonline",
    "farmersshop",
    "vedes",
    "pokeice",
}

BASE_DISCOVER_V3 = monitor.discover_product_links
BASE_INSPECT_V3 = monitor.inspect_product

MUELLER_DISCOVERY_PATHS = [
    "/b/pokemon/",
    "/c/spielwaren/spiele-puzzles/sammelkarten/",
]
MUELLER_ANNIVERSARY_RE = re.compile(
    r"(?:\b30th\b|30th[-\s]?(?:anniversary|celebration)|\b30\s*jahre\b|30[-\s]?jahre|30\.\s*jahre|30\s*years)",
    re.I,
)
MUELLER_SEALED_RE = re.compile(
    r"(?:booster|display|box|collection|kollektion|tin|bundle|blister|elite\s*trainer|\betb\b|"
    r"deck|ultra\s*premium|premium\s*collection|poster|binder|ordner|sticker|mini\s*tin|case)",
    re.I,
)
MUELLER_TCG_RE = re.compile(r"(?:sammelkart|trading\s*card|\btcg\b)", re.I)


def _same_host(url, base):
    a = urlparse(url).netloc.lower().removeprefix("www.")
    b = urlparse(base).netloc.lower().removeprefix("www.")
    return bool(a and a == b)


def _mueller_clean_url(url, base):
    parsed = urlparse(url)
    base_parsed = urlparse(base)
    if parsed.netloc and parsed.netloc.lower().removeprefix("www.") == base_parsed.netloc.lower().removeprefix("www."):
        query = f"?{parsed.query}" if parsed.query else ""
        return f"{base_parsed.scheme}://{base_parsed.netloc}{parsed.path}{query}"
    return url


def discover_with_mueller_reader(shop, known_product_urls=None):
    if shop.get("id") != "mueller":
        return BASE_DISCOVER_V3(shop, known_product_urls=known_product_urls)

    links = {}
    for known_url in known_product_urls or []:
        if _same_host(known_url, shop["base"]):
            links.setdefault(_mueller_clean_url(known_url, shop["base"]), "")

    reachable = False
    first_error = None
    for path in MUELLER_DISCOVERY_PATHS:
        source_url = urljoin(shop["base"], path)
        try:
            response = monitor.fetch(source_url, attempts=1, reader_fallback=True)
            reachable = True
        except Exception as exc:
            if first_error is None:
                first_error = exc
            continue

        candidates = []
        if getattr(response, "_reader_fallback", False):
            candidates.extend(monitor.discovery_links_from_markdown(response.text))
        else:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(response.text, "html.parser")
            candidates.extend(
                (a.get("href", ""), monitor.normalized_text(a.get_text(" ", strip=True)))
                for a in soup.find_all("a", href=True)
            )

        for href, label in candidates:
            # discovery_links_from_markdown returns (href, label); keep the same
            # order for HTML candidates above.
            context = f"{label} {href}"
            if "pokemon" not in context.lower() and "pokémon" not in context.lower():
                continue
            if not MUELLER_ANNIVERSARY_RE.search(context):
                continue
            if not MUELLER_SEALED_RE.search(context):
                continue
            candidate = _mueller_clean_url(urljoin(source_url, href), shop["base"])
            if not _same_host(candidate, shop["base"]):
                continue
            if "/p/" not in urlparse(candidate).path.lower():
                continue
            links.setdefault(candidate, monitor.normalized_text(label))

    if not reachable:
        raise RuntimeError(f"Müller Reader-Fallback nicht erreichbar ({first_error})")
    if not links:
        print("Müller Reader-Fallback erreichbar – aktuell keine passenden EN-30th-Kandidaten gelistet")
    else:
        print(f"Müller Reader-Fallback: {len(links)} 30th-Kandidaten")
    return links


def inspect_with_mueller_reader(shop, url, link_title):
    # Gildis' 30th category page used to be retained as if it were a product.
    if shop.get("id") == "gildis":
        path = urlparse(url).path.rstrip("/").lower()
        if path == "/en/pokemon-tcg/30th-celebration":
            return None

    if shop.get("id") != "mueller":
        return BASE_INSPECT_V3(shop, url, link_title)

    response = monitor.fetch(url, attempts=1, reader_fallback=True)
    text = monitor.normalized_text(response.text)
    title = monitor.normalized_text(link_title)
    if not title:
        heading = re.search(r"(?:^|\n)#\s+([^\n]{4,250})", response.text)
        if heading:
            title = monitor.normalized_text(heading.group(1))
    if not title:
        slug = urlparse(url).path.rstrip("/").split("/")[-1]
        title = monitor.normalized_text(slug.replace("-", " "))

    context = f"{title} {url}"
    if "pokemon" not in (context + " " + text).lower() and "pokémon" not in (context + " " + text).lower():
        return None
    if not MUELLER_ANNIVERSARY_RE.search(context):
        return None
    if not MUELLER_SEALED_RE.search(context):
        return None
    if not MUELLER_TCG_RE.search(f"{title} {text}"):
        return None

    # User wants English products only. Müller is a German storefront, so do
    # not infer English from the page locale; require an explicit EN marker.
    language_context = f"{title} " + " ".join(re.findall(
        r"(?:sprache|language)\s*[:\-]?\s*.{0,60}", text, re.I
    ))
    if not monitor.is_english_context(language_context):
        return None
    if monitor.is_excluded_language(f"{title} {url}"):
        return None

    state = monitor.availability_from_text(text)
    price = ""
    m = re.search(r"(?:€\s*([0-9]+[.,][0-9]{2})|([0-9]+[.,][0-9]{2})\s*€)", text)
    if m:
        price = (m.group(1) or m.group(2)).replace(",", ".")

    return {
        "shop": shop["name"],
        "shop_id": shop["id"],
        "title": title,
        "url": _mueller_clean_url(url, shop["base"]),
        "state": state,
        "available": state in {"IN_STOCK", "LOW_STOCK"},
        "price": price,
    }


monitor.discover_product_links = discover_with_mueller_reader
monitor.inspect_product = inspect_with_mueller_reader


if __name__ == "__main__":
    mode = os.environ.get("MONITOR_MODE", "full").strip().lower()
    if mode == "main":
        skipped = BLOCKED | DEGRADED_PROSPECT_IDS
        monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop["id"] not in skipped]
        prospect_count = sum(1 for shop in monitor.SHOPS if shop["id"] in PROSPECT_IDS)
        print(
            f"Monitor-Modus: stabil – {len(monitor.SHOPS)} Shops, "
            f"davon {prospect_count} deutsche Prospect-Shops; degraded Shops übersprungen"
        )
    elif mode == "blocked":
        sentinel_id = "cardsrfun"
        retry_ids = BLOCKED | DEGRADED_PROSPECT_IDS | {sentinel_id}
        monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop["id"] in retry_ids]
        print(
            f"Monitor-Modus: degraded – {len(monitor.SHOPS) - 1} Retry-Shops "
            f"+ CardsRfun-Sentinel"
        )
    else:
        prospect_count = sum(1 for shop in monitor.SHOPS if shop["id"] in PROSPECT_IDS)
        print(
            f"Monitor-Modus: vollständig – {len(monitor.SHOPS)} Shops, "
            f"davon {prospect_count} deutsche Prospect-Shops"
        )
    monitor.main()
