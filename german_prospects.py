import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup


PROSPECTS = [
    {
        "id": "cardbuddys",
        "name": "CardBuddys",
        "base": "https://cardbuddys.de",
        "discovery": "/search?q=30th&type=product",
        "prospect_discoveries": [
            {"path": "/search?q=30th&type=product"},
            {"path": "/collections/pokemon"},
            {"path": "/collections/pokemon-boxen"},
            {"path": "/collections/pokemon-displays-booster"},
        ],
    },
    {
        "id": "pokeherze",
        "name": "PokeHerze",
        "base": "https://pokeherze.de",
        "discovery": "/collections/pokemon-englisch",
        "prospect_discoveries": [
            {"path": "/collections/pokemon-englisch", "english": True},
            {"path": "/collections/booster-englisch", "english": True},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "cardcosmos",
        "name": "cardcosmos",
        "base": "https://cardcosmos.de",
        "discovery": "/collections/pokemon-karten-englisch",
        "prospect_discoveries": [
            {"path": "/collections/pokemon-karten-englisch", "english": True},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "eternalgame",
        "name": "EternalGame",
        "base": "https://eternalgame.de",
        "discovery": "/collections/pokemon-collections-englisch",
        "prospect_discoveries": [
            {"path": "/collections/pokemon-collections-englisch", "english": True},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "magicfeel",
        "name": "Magic Feel",
        "base": "https://www.magic-feel.de",
        "discovery": "/pokemon/",
        "prospect_discoveries": [
            {"path": "/pokemon/"},
            {"path": "/search?sSearch=30th"},
        ],
    },
    {
        "id": "gatetothegames",
        "name": "Gate to the Games",
        "base": "https://www.gate-to-the-games.de",
        "discovery": "/Pokemon-Karten/Pokemon-Sammelkarten/",
        "prospect_discoveries": [
            {"path": "/Pokemon-Karten/Pokemon-Sammelkarten/"},
            {"path": "/Pokemon-Karten/Pokemon-Displays/"},
            {"path": "/Pokemon-Karten/Pokemon-Booster/"},
            {"path": "/Pokemon-Karten/Sonderboxen/"},
            {"path": "/Pokemon-Karten/Pokemon-Tin-Boxen/"},
        ],
    },
    {
        "id": "traderonline",
        "name": "Trader-Online",
        "base": "https://trader-online.de",
        "discovery": "/en/world-of-pokemon/",
        "prospect_discoveries": [
            {"path": "/en/world-of-pokemon/"},
            {"path": "/en/search?sSearch=30th"},
        ],
    },
    {
        "id": "pokeice",
        "name": "PokeIce",
        "base": "https://pokeice.com",
        "discovery": "/shop-pokemon/",
        "prospect_discoveries": [
            {"path": "/shop-pokemon/"},
            {"path": "/?s=30th&post_type=product"},
        ],
    },
    {
        "id": "farmersshop",
        "name": "Farmers Shop",
        "base": "https://farmers-shop.de",
        "discovery": "/SAMMELKARTEN-STICKER",
        "prospect_discoveries": [
            {"path": "/SAMMELKARTEN-STICKER"},
            {"path": "/?qs=30th"},
        ],
    },
    {
        "id": "vedes",
        "name": "VEDES",
        "base": "https://www.vedes.com",
        "discovery": "/m/pokemon-sammelkarten",
        "prospect_discoveries": [
            {"path": "/m/pokemon-sammelkarten"},
        ],
    },
    {
        "id": "smythstoys",
        "name": "Smyths Toys",
        "base": "https://www.smythstoys.com",
        "discovery": "/de/de-de/spielzeug/action-spielzeug/pokemon/pokemon-karten/c/SM1001012002",
        "prospect_discoveries": [
            {"path": "/de/de-de/spielzeug/action-spielzeug/pokemon/pokemon-karten/c/SM1001012002"},
        ],
    },
    {
        "id": "lotticards",
        "name": "LottiCards",
        "base": "https://www.lotticards.de",
        "discovery": "/pokemon-sammelkarten",
        "prospect_discoveries": [
            {"path": "/pokemon-sammelkarten"},
            {"path": "/Bestseller__englische-karten", "english": True},
            {"path": "/?qs=30th"},
        ],
    },
]

PROSPECT_IDS = {shop["id"] for shop in PROSPECTS}
DISCOVERED_ENGLISH = set()

ANNIVERSARY_RE = re.compile(
    r"(?:\b30th\b|30th[-\s]?(?:anniversary|celebration)|\b30\s*jahre\b|30[-\s]?jahre|30\.\s*jahre|30\s*years)",
    re.I,
)
PRODUCTISH_RE = re.compile(
    r"(?:/products?/|/product-page/|/p/\d+|/artikel/|\.html?(?:$|[?#]))",
    re.I,
)
SEALED_RE = re.compile(
    r"(?:booster|display|box|collection|kollektion|tin|bundle|blister|elite\s*trainer|\betb\b|"
    r"deck|ultra\s*premium|premium\s*collection|poster|binder|ordner|sticker|mini\s*tin|case|"
    r"booster\s*pack|battle\s*deck|figure\s*collection|top[-\s]?trainer|trainer[-\s]?box)",
    re.I,
)
TARGET_RE = re.compile(
    r"(?:ultra[-\s]*premium|\bupc\b|elite[-\s]*trainer[-\s]*box|\betb\b|top[-\s]*trainer[-\s]*box|pokemon[-\s]*center.*trainer[-\s]*box)",
    re.I,
)
SINGLE_RE = re.compile(
    r"(?:\bsingle\s*card\b|\beinzelkarte\b|\bcommon\b|\buncommon\b|\breverse\s*holo\b|"
    r"\billustration\s*rare\b|\bspecial\s*illustration\s*rare\b|\bpsa\s*\d|\bbgs\s*\d|\bcgc\s*\d|"
    r"\bnear\s*mint\b|\bplayed\b)",
    re.I,
)
GENERIC_TITLES = {
    "so nice you’re here!",
    "so nice you're here!",
    "welcome",
    "shop",
    "pokemon",
    "pokémon",
}
STRONG_SOLD_OUT = (
    "sold out",
    "out of stock",
    "ausverkauft",
    "uitverkocht",
    "niet op voorraad",
    "nicht vorrätig",
    "momentan nicht verfügbar",
    "aktuell nicht auf lager",
    "derzeit nicht auf lager",
    "nicht am lager",
    "artikel zurzeit vergriffen",
)


def _same_host(url, base):
    a = urlparse(url).netloc.lower().removeprefix("www.")
    b = urlparse(base).netloc.lower().removeprefix("www.")
    return bool(a and a == b)


def _clean(url):
    return str(url or "").split("#", 1)[0]


def _explicit_non_english(monitor, text):
    if monitor.is_excluded_language(text):
        return True
    plain = re.sub(r"https?://\S+", " ", monitor.normalized_text(text).lower())
    return bool(re.search(
        r"(?:^|[\s(/|_\-])(?:jpn|jp|jap|kor|kr|korean|s-ch|sch|chs|cht|cn|de|ger)(?:$|[\s)/|_\-])",
        plain,
        re.I,
    ))


def _looks_sealed(text):
    value = str(text or "")
    if SINGLE_RE.search(value) and not SEALED_RE.search(value):
        return False
    return bool(SEALED_RE.search(value))


def _derive_title(url):
    path = urlparse(url).path.rstrip("/")
    parts = [p for p in path.split("/") if p]
    if not parts:
        return ""
    if "p" in parts and parts[-1].isdigit() and len(parts) >= 2:
        slug = parts[-2]
    else:
        slug = parts[-1]
    return re.sub(r"[-_]+", " ", slug).strip().title()


def install(monitor):
    base_discover = monitor.discover_product_links
    base_inspect = monitor.inspect_product
    base_product_is_relevant = monitor.product_is_relevant
    base_shopify_variant_state = monitor.shopify_variant_state
    base_send_ntfy = monitor.send_ntfy

    monitor.STOCK_TRUE.update({
        "sofort versandfertig",
        "ready for shipping",
    })
    monitor.STOCK_FALSE.update({
        "nicht am lager",
        "this item is not on stock and has to be re-ordered",
        "artikel zurzeit vergriffen",
        "bei verfügbarkeit benachrichtigen",
        "to delivery alarm",
    })
    monitor.LOW_STOCK_MARKERS.update({
        "only 1 item on stock",
        "only 2 items on stock",
        "only 3 items on stock",
        "only 4 items on stock",
        "only 5 items on stock",
        "only 6 items on stock",
    })
    monitor.PREORDER_MARKERS.update({"preorder now"})
    monitor.COMING_SOON_MARKERS.update({"available on "})

    existing = {shop["id"] for shop in monitor.SHOPS}
    for spec in PROSPECTS:
        if spec["id"] in existing:
            continue
        shop = dict(spec)
        shop.update({
            "assume_english": False,
            "allow_empty": True,
            "reader_fallback": True,
            "prospect": True,
            "sealed_only": True,
        })
        monitor.SHOPS.append(shop)

    old = monitor.load_status()
    old_shops = old.get("shops", {}) if isinstance(old, dict) else {}
    baseline_hosts = {
        urlparse(shop["base"]).netloc.lower().removeprefix("www.")
        for shop in PROSPECTS
        if shop["id"] not in old_shops
    }

    def discover(shop, known_product_urls=None):
        if not shop.get("prospect"):
            return base_discover(shop, known_product_urls=known_product_urls)

        links = {}
        known_product_urls = known_product_urls or []
        for known_url in known_product_urls:
            if _same_host(known_url, shop["base"]):
                links.setdefault(_clean(known_url), "")

        # Direct seeds are retained from the old wave data but live on the shop
        # definition now, so there is no separate registry or seed module.
        for seed in shop.get("direct_seeds", []):
            candidate = _clean(urljoin(shop["base"], seed))
            if _same_host(candidate, shop["base"]) and ANNIVERSARY_RE.search(candidate) and TARGET_RE.search(candidate):
                links.setdefault(candidate, "")

        reachable = False
        first_error = None
        seen_sources = set()
        for source in shop.get("prospect_discoveries", [{"path": shop["discovery"]}]):
            path = source.get("path", "") if isinstance(source, dict) else str(source)
            english_source = bool(source.get("english")) if isinstance(source, dict) else False
            url = urljoin(shop["base"], path)
            if url in seen_sources:
                continue
            seen_sources.add(url)
            try:
                response = monitor.fetch(url, attempts=1, reader_fallback=True)
                reachable = True
            except Exception as exc:
                if first_error is None:
                    first_error = exc
                continue

            soup = BeautifulSoup(response.text, "html.parser")
            candidates = [
                (anchor.get("href", ""), monitor.normalized_text(anchor.get_text(" ", strip=True)))
                for anchor in soup.find_all("a", href=True)
            ]
            if getattr(response, "_reader_fallback", False):
                candidates.extend(monitor.discovery_links_from_markdown(response.text))

            for href, label in candidates:
                if getattr(response, "_reader_fallback", False):
                    href = monitor.normalize_reader_link(href, shop["base"])
                context = f"{label} {href}"
                if not ANNIVERSARY_RE.search(context):
                    continue
                if not TARGET_RE.search(context):
                    continue
                candidate = _clean(urljoin(url, href))
                if not _same_host(candidate, shop["base"]):
                    continue
                if candidate.rstrip("/") == url.rstrip("/"):
                    continue
                candidate_path = urlparse(candidate).path
                # Shopify links are easy to identify. Other retailers often use
                # clean product slugs, so accept a 30th-labelled link when its
                # label itself looks like sealed Pokémon merchandise.
                if not PRODUCTISH_RE.search(candidate) and not _looks_sealed(label):
                    continue
                links.setdefault(candidate, label)
                if english_source:
                    DISCOVERED_ENGLISH.add(candidate.split("?", 1)[0])

            # Some search/category templates embed canonical product links.
            for node in soup.find_all("link", href=True):
                href = node.get("href", "")
                if not ANNIVERSARY_RE.search(href) or not TARGET_RE.search(href):
                    continue
                candidate = _clean(urljoin(url, href))
                if _same_host(candidate, shop["base"]) and PRODUCTISH_RE.search(candidate):
                    links.setdefault(candidate, "")
                    if english_source:
                        DISCOVERED_ENGLISH.add(candidate.split("?", 1)[0])

        if not reachable:
            raise RuntimeError(f"kein Prospect-Discovery-Endpunkt erreichbar ({first_error})")
        return links

    def product_is_relevant(title, page_text, shop, url=""):
        if base_product_is_relevant(title, page_text, shop, url):
            return True
        if not shop.get("prospect"):
            return False

        title_text = monitor.normalized_text(title)
        context = f"{title_text} {url}"
        if not ANNIVERSARY_RE.search(context):
            return False
        if "pokemon" not in (title_text + " " + page_text).lower() and "pokémon" not in (title_text + " " + page_text).lower():
            return False
        if _explicit_non_english(monitor, f"{title_text} {url}"):
            return False

        clean_url = url.split("?", 1)[0]
        if clean_url in DISCOVERED_ENGLISH:
            return True

        explicit_language = " ".join(re.findall(
            r"(?:language|langue|sprache|taal)\s*[:\-]?\s*.{0,50}",
            page_text,
            re.I,
        ))
        english_context = f"{title_text} {explicit_language}"
        return monitor.is_english_context(english_context) and not _explicit_non_english(monitor, english_context)

    def shopify_variant_state(url, page_html, soup, shop):
        result = base_shopify_variant_state(url, page_html, soup, shop)
        if not result:
            return result
        state, title, price = result
        detail_text = monitor.product_detail_text(soup)
        lower = monitor.normalized_text(detail_text).lower()

        # Explicit visible product-page sold-out language is stronger than
        # stale Shopify variant or JSON-LD availability.
        if any(marker in lower for marker in STRONG_SOLD_OUT):
            state = "OUT_OF_STOCK"
        else:
            detail_state = monitor.availability_from_text(detail_text)
            if detail_state == "COMING_SOON" and state in {"PREORDER", "OUT_OF_STOCK"}:
                state = "COMING_SOON"
            elif detail_state == "LOW_STOCK" and state == "IN_STOCK":
                state = "LOW_STOCK"

        # Shopify product.js prices are integer minor units.
        if isinstance(price, int):
            price = f"{price / 100:.2f}"
        elif isinstance(price, str) and re.fullmatch(r"\d+", price.strip()):
            price = f"{int(price.strip()) / 100:.2f}"
        return state, title, price

    def inspect(shop, url, link_title):
        path = urlparse(url).path.lower()
        if "/collections/" in path and "/products/" not in path:
            return None
        product = base_inspect(shop, url, link_title)
        if not product:
            return None

        title = monitor.normalized_text(product.get("title", ""))
        if title.lower() in GENERIC_TITLES or len(title) < 4:
            replacement = monitor.normalized_text(link_title)
            if not replacement or not ANNIVERSARY_RE.search(replacement):
                replacement = _derive_title(url)
            if replacement:
                product["title"] = replacement
                title = replacement

        if shop.get("prospect"):
            if _explicit_non_english(monitor, f"{title} {url}"):
                return None
            if shop.get("sealed_only") and not _looks_sealed(f"{title} {url}"):
                return None
        return product

    def send_ntfy(title, message, click_url=None, priority="urgent"):
        host = urlparse(click_url or "").netloc.lower().removeprefix("www.")
        if host in baseline_hosts and "Neues 30th" in title:
            print("Baseline: neue Prospect-Shop-Bestandsmeldung unterdrückt", click_url)
            return
        return base_send_ntfy(title, message, click_url, priority)

    monitor.discover_product_links = discover
    monitor.product_is_relevant = product_is_relevant
    monitor.shopify_variant_state = shopify_variant_state
    monitor.inspect_product = inspect
    monitor.send_ntfy = send_ntfy

    return PROSPECT_IDS
