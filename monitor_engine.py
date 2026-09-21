"""Single execution engine for the Pokémon 30th monitor.

The former core/discovery/fallback/retail/runtime modules are kept as isolated
internal layers so their state cannot collide, but they now live in one file.
`monitor.py` is the only public runner; `retailer_catalog.py` is the shop data.
"""

import sys as _sys
import types as _types

import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup


STATUS_FILE = Path("status.json")
NTFY_TOPIC = os.environ["NTFY_TOPIC"]
NTFY_URL = f"https://ntfy.sh/{NTFY_TOPIC}"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/140.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/json",
    "Accept-Language": "en-US,en;q=0.9,de;q=0.7",
}

RETAIL_RELAY_HOSTS = {"tcg-love.de", "www.tcg-love.de", "netto-online.de", "www.netto-online.de"}
RETAIL_RELAY_AUDIENCE = "pokemon-30th-control-center"


def relay_fetch(url):
    relay_url = os.environ.get("RETAIL_RELAY_URL", "").strip()
    host = urlparse(url).netloc.lower()
    if not relay_url or host not in RETAIL_RELAY_HOSTS:
        return None

    oidc_url = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL", "").strip()
    oidc_request_token = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "").strip()
    if not oidc_url or not oidc_request_token:
        raise RuntimeError("retail relay unavailable: GitHub OIDC environment missing")

    separator = "&" if "?" in oidc_url else "?"
    token_response = requests.get(
        oidc_url + separator + "audience=" + RETAIL_RELAY_AUDIENCE,
        headers={"Authorization": "Bearer " + oidc_request_token},
        timeout=(5, 10),
    )
    token_response.raise_for_status()
    oidc_token = token_response.json().get("value", "")
    if not oidc_token:
        raise RuntimeError("retail relay unavailable: empty GitHub OIDC token")

    response = requests.post(
        relay_url,
        json={"url": url},
        headers={"Authorization": "Bearer " + oidc_token},
        timeout=(5, 20),
    )
    response.raise_for_status()
    if not response.text.strip():
        raise RuntimeError("empty retail relay response")
    response._retail_relay = True
    return response

# Shops with confirmed 30th Celebration / English Pokémon coverage.
# The monitor discovers products dynamically; no fixed product list is used.
SHOPS = [
    {"id": "cardsrfun", "name": "CardsRfun", "base": "https://cardsrfun.de", "discovery": "/en/collections/30th-celebration", "assume_english": True},
    {"id": "rarecards", "name": "RareCards", "base": "https://rarecards.nl", "discovery": "/collections/pre-order-pokemon", "assume_english": False},
    {"id": "kingcards", "name": "King Cards", "base": "https://www.kingcards.nl", "discovery": "/en/collections/kopie-pre-orders", "assume_english": False},
    {"id": "nosticcards", "name": "Nostic Cards", "base": "https://www.nostic-cards.nl", "discovery": "/en/collections/pre-orders", "assume_english": False},
    {"id": "outpostbrussels", "name": "Outpost Brussels", "base": "https://outpostbrussels.be", "discovery": "/en/collections/preorders/en", "assume_english": False},
    {"id": "lichcards", "name": "Lichcards", "base": "https://lichcards.nl", "discovery": "/en/search?q=30th%20Celebration", "assume_english": False},
    {"id": "cardcorner", "name": "Card-Corner", "base": "https://www.card-corner.de", "discovery": "/pokemon-30th-celebration", "assume_english": False},
    {"id": "geeksheaven", "name": "GeeksHeaven", "base": "https://geeksheaven.de", "discovery": "/search?q=30th%20Celebration", "assume_english": False},
    {"id": "rubygator", "name": "RubyGator", "base": "https://rubygator.nl", "discovery": "/search?q=30th%20Celebration", "assume_english": False},
    {"id": "spellenhuis", "name": "Spellenhuis", "base": "https://www.spellenhuis.nl", "discovery": "/trading-cards/pokemon/", "assume_english": False, "max_workers": 1, "listing_only": True},
    {"id": "danihagebeuk", "name": "DaniHagebeukTCG", "base": "https://danihagebeuktcg.nl", "discovery": "/en/search?q=30th%20Celebration", "assume_english": False},
    {"id": "poketcgcenter", "name": "PokéTCGCenter", "base": "https://poketcgcenter.com", "discovery": "/?s=30th+Celebration", "assume_english": False},
    {"id": "pokeelite", "name": "PokéElite TCG", "base": "https://pokeelitetcg.com", "discovery": "/en/collections/30-aniversario", "assume_english": False},
    {"id": "tcgviert", "name": "TCGviert", "base": "https://tcgviert.com", "discovery": "/collections/brandneu", "assume_english": False, "broad_discovery": True, "allow_empty": True},
    {"id": "bazaarofmagic", "name": "Bazaar of Magic", "base": "https://www.bazaarofmagic.eu", "discovery": "/en-WW/c/pokemon-tcg/1000399?view=table&items=220", "assume_english": False, "broad_discovery": True, "allow_empty": True, "discovery_pages": 10, "discovery_keyword_filter": True},
    {"id": "gildis", "name": "Gildis", "base": "https://gildis.pl", "discovery": "/en/Pokemon-TCG/30th-Celebration/", "assume_english": False},
    {"id": "tcgdistro", "name": "TCGDistro", "base": "https://thetcgdistro.com", "discovery": "/de/collections/pokemon-etb", "assume_english": False, "broad_discovery": False, "allow_empty": False, "reader_fallback": False, "fallback_discoveries": ["/products.json?limit=250", "/sitemap_products_1.xml?from=all&to=zzzz", "/de/collections/pokemon-etb", "/de/collections/pokemon-pre-order", "/de/collections/all?page=2"], "fallback_product_urls": ["/de/products/pokemon-30th-anniversary-etb-pre-order-english", "/de/products/pokemon-3oth-anniversary-upc-pre-order-english", "/de/products/pokemon-3oth-anniversary-upc-sealed-case-x4-upc-pre-order-english", "/de/products/pokemon-30th-anniversary-etb-case-pre-order-x10-etb-english", "/de/products/pokemon-30th-anniversary-booster-bundle-box-x25-bundles-pre-order-english"]},
    {"id": "collgamers", "name": "CollGamers", "base": "https://collgamers.nl", "discovery": "/en", "assume_english": True, "reader_fallback": False, "fallback_discoveries": ["/products.json?limit=250", "/sitemap.xml", "/sitemap_products_1.xml?from=all&to=zzzz"]},
    {"id": "tcgshop", "name": "TCGshop", "base": "https://www.tcgshop.eu", "discovery": "/", "assume_english": False, "broad_discovery": True, "allow_empty": True},
    {"id": "pokemonplug", "name": "Pokemon Plug", "base": "https://pokemonplug.com", "discovery": "/collections/30th-anniversary", "assume_english": True},
    {"id": "pocketgames", "name": "PocketGames", "base": "https://pocketgames.nl", "discovery": "/collections/pre-orders", "assume_english": False, "broad_discovery": False, "allow_empty": False, "reader_fallback": False, "fallback_discoveries": ["/products.json?limit=250", "/sitemap.xml", "/sitemap_index.xml", "/robots.txt"]},
    {"id": "catchyourcards", "name": "CatchYourCards", "base": "https://catchyourcards.nl", "discovery": "/categorie/pokemon/30th-celebration/", "assume_english": False, "reader_fallback": False, "fallback_discoveries": ["/products.json?limit=250", "/sitemap.xml", "/sitemap_index.xml", "/robots.txt"]},
    {"id": "gamesisland", "name": "Games Island", "base": "https://games-island.eu", "discovery": "/en/m/Pokemon", "assume_english": False, "broad_discovery": True, "allow_empty": True, "discovery_pages": 4, "discovery_timeout": 120, "discovery_keyword_filter": True, "fallback_discoveries": ["/sitemap.xml", "/sitemap_index.xml"]},
]

ENGLISH_MARKERS = {
    "english", "eng", "en", "englisch", "engels", "anglais", "inglés", "ingles",
    "english version", "language english", "card language english",
}
EXCLUDED_LANGUAGE_MARKERS = {
    "german", "deutsch", "de", "japanese", "japanisch", "jp", "japonais",
    "français", "french", "französisch", "spanish", "spanisch", "español",
    "italian", "italienisch", "korean", "koreanisch", "chinese", "chinesisch",
    "portuguese", "portugiesisch", "polish", "polnisch",
}
STOCK_TRUE = {
    "in stock", "add to cart", "in den warenkorb", "auf lager", "auf lagernd",
    "available", "add", "op voorraad", "beschikbaar", "dostępny",
    "dostępność - 3 dni", "in voorraad",
}
STOCK_FALSE = {
    "sold out", "out of stock", "ausverkauft", "nicht vorrätig", "unavailable",
    "uitverkocht", "niet op voorraad", "agotado", "indisponible",
    "brak w magazynie", "wyprzedane", "no disponible",
}
PREORDER_MARKERS = {
    "pre-order", "preorder", "pre order", "vorbestellen", "vorbestellung",
    "pre-commande", "précommande", "reserva", "preventa",
}
LOW_STOCK_MARKERS = {
    "low stock", "very low stock", "geringer bestand", "nur noch", "few left",
    "limited stock", "only 1 left", "only 2 left", "only 3 left",
    "beperkte voorraad",
}
COMING_SOON_MARKERS = {
    "coming soon", "demnächst", "bald verfügbar", "bald erhältlich",
    "bald vorbestellbar", "verkauf startet bald", "noch nicht verfügbar",
    "not yet available", "binnenkort", "bientôt disponible",
    "prochainement", "wkrótce", "zapytaj o dostępność",
}

THREAD_LOCAL = __import__("threading").local()
CATALOG_PRODUCTS = {}
RUN_DEADLINE = None

ASSET_EXTENSIONS = (
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".avif", ".ico",
    ".css", ".js", ".mjs", ".map", ".woff", ".woff2", ".ttf", ".otf",
)


def is_asset_url(url):
    return urlparse(str(url or "")).path.lower().endswith(ASSET_EXTENSIONS)


def get_session():
    session = getattr(THREAD_LOCAL, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update(HEADERS)
        THREAD_LOCAL.session = session
    return session


def load_status():
    if not STATUS_FILE.exists():
        return {"products": {}, "shops": {}}
    try:
        raw = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and "products" in raw:
            return raw
        # Migrate the old flat CardsRfun format.
        return {"products": raw if isinstance(raw, dict) else {}, "shops": {}}
    except Exception:
        return {"products": {}, "shops": {}}


def save_status(status):
    STATUS_FILE.write_text(
        json.dumps(status, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def send_ntfy(title, message, click_url=None, priority="urgent"):
    headers = {
        # HTTP header values are encoded by requests as latin-1; keep the
        # metadata ASCII-only and put emoji in the message body instead.
        "Title": title.encode("ascii", "ignore").decode().strip() or "Pokemon 30th Monitor",
        "Priority": priority,
        "Tags": "pokemon,rotating_light",
    }
    if click_url:
        headers["Click"] = click_url
    response = get_session().post(
        NTFY_URL,
        data=message.encode("utf-8"),
        headers=headers,
        timeout=20,
    )
    response.raise_for_status()


def normalized_text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def is_english_context(text):
    t = normalized_text(text).lower()
    if not t:
        return False
    # Exact-ish tokens prevent false positives from words containing "en".
    tokens = set(re.findall(r"[a-zà-ÿ]+", t))
    if tokens & {"german", "deutsch", "japanese", "japanisch", "français", "french", "spanish", "spanisch", "español", "korean", "koreanisch"}:
        return False
    if re.search(r"\b(?:english|englisch|engels|anglais|inglés|ingles)\b", t):
        return True
    if re.search(r"\b(?:language|langue|sprache|taal)\s*[:\-]?\s*(?:en|eng|english|englisch|engels|anglais|inglés)\b", t):
        return True
    if re.search(r"(?:^|[\s\-_(/])en(?:[\s\-_)/]|$)", t):
        return True
    return False


def is_excluded_language(text):
    t = normalized_text(text).lower()
    if re.search(r"\b(?:german|deutsch|japanese|japanisch|french|français|spanish|spanisch|español|korean|koreanisch|italian|italienisch|chinese|chinesisch)\b", t):
        return True
    # Language codes only when presented as a token/label, not arbitrary substrings.
    if re.search(r"(?:language|langue|sprache|taal)\s*[:\-]?\s*(?:de|jp|fr|es|it|kr|cn)\b", t):
        return True
    return False


def product_is_relevant(title, page_text, shop, url=""):
    title_text = normalized_text(title)
    lower_title = title_text.lower()
    lower_url = url.lower()
    lower_page = normalized_text(page_text).lower()

    # The product itself must mention 30th Celebration. Never use the whole
    # page for this test because headers/recommendations/navigation can mention
    # 30th products unrelated to the product being inspected.
    product_context = f"{lower_title} {lower_url}"
    if not any(term in product_context for term in ("30th celebration", "30th-celebration", "30th anniversary")):
        explicit_set = " ".join(re.findall(
            r"(?:set|collection|serie|series|edition|produkt|product)\\s*[:\\-]?\\s*.{0,80}",
            page_text,
            re.I
        )).lower()
        if not any(term in explicit_set for term in ("30th celebration", "30th-celebration", "30th anniversary")):
            return False

    # Do not inspect the entire page for language exclusions: shop navigation
    # often contains filters for German/Japanese/French etc. That caused valid
    # English products to be discarded. Look specifically at title, URL and
    # explicit language/specification phrases instead.
    explicit_language = (
        f"{title_text} {url} "
        + " ".join(re.findall(
            r"(?:language|langue|sprache|taal)\s*[:\-]?\s*.{0,40}",
            page_text,
            re.I
        ))
    )

    if is_excluded_language(f"{title_text} {url}"):
        return False

    if shop.get("assume_english") or "/en/" in lower_url or lower_url.startswith("https://en."):
        return True

    if re.search(r"\b(?:language|langue|sprache|taal)\s*[:\-]?\s*(?:english|englisch|engels|anglais|inglés|ingles)\b", explicit_language, re.I):
        return True

    if re.search(r"\b(?:english|englisch|engels|anglais|inglés|ingles)\b", title_text, re.I):
        return True

    if re.search(r"(?:^|[\s\-_(/])(?:en|eng)(?:[\s\-_)/]|$)", title_text.lower()):
        return True

    # Some EU shops label the English product in the structured data rather
    # than the visible title. A clean "English" occurrence is enough when the
    # title itself has no contradictory language marker.
    if is_english_context(page_text) and not is_excluded_language(title_text):
        return True

    return False


def reader_proxy_urls(url):
    target = url.split("://", 1)[-1]
    parsed = urlparse(url)
    google_host = parsed.netloc.replace(".", "-") + ".translate.goog"
    google_url = f"https://{google_host}{parsed.path}"
    if parsed.query:
        google_url += "?" + parsed.query
    google_url += ("&" if "?" in google_url else "?") + "_x_tr_sl=auto&_x_tr_tl=en&_x_tr_hl=en"

    # Keep the fallback chain short. Public proxy services can be slower and
    # less reliable than the shop itself; one or two fallbacks are enough.
    return [
        "https://r.jina.ai/http://" + target,
        google_url,
    ]


def normalize_reader_link(href, base_url):
    parsed = urlparse(href)
    base = urlparse(base_url)
    if parsed.netloc.endswith(".translate.goog"):
        return urljoin(base_url, parsed.path)
    return href


def fetch(url, attempts=2, reader_fallback=False):
    last_error = None
    blocked_status = None
    for attempt in range(attempts):
        try:
            if RUN_DEADLINE is not None and time.monotonic() >= RUN_DEADLINE:
                raise TimeoutError("globales Laufzeitlimit erreicht")
            r = get_session().get(url, timeout=(4, 8))
            if r.status_code in (403, 423, 429, 500, 502, 503, 504):
                if r.status_code in (403, 423):
                    blocked_status = r.status_code
                    raise requests.HTTPError(f"HTTP {r.status_code}")
                retry_after = r.headers.get("Retry-After")
                if r.status_code == 429 and retry_after and attempt < attempts - 1:
                    try:
                        time.sleep(min(float(retry_after), 20.0))
                    except ValueError:
                        time.sleep(min(2 ** attempt, 20.0))
                raise requests.HTTPError(f"HTTP {r.status_code}")
            r.raise_for_status()
            if not r.text.strip():
                raise RuntimeError("empty response")
            return r
        except Exception as exc:
            last_error = exc
            if blocked_status in (403, 423):
                break
            if attempt < attempts - 1:
                time.sleep(2 ** attempt)

    if reader_fallback:
        reader_errors = []
        proxy_limit = int(os.environ.get("READER_PROXY_LIMIT", "1"))
        for proxy_url in reader_proxy_urls(url)[:max(1, proxy_limit)]:
            try:
                if RUN_DEADLINE is not None and time.monotonic() >= RUN_DEADLINE:
                    raise TimeoutError("globales Laufzeitlimit erreicht")
                r = get_session().get(proxy_url, timeout=(4, 7))
                r.raise_for_status()
                if not r.text.strip():
                    raise RuntimeError("empty reader response")
                r._reader_fallback = True
                r._reader_proxy_url = proxy_url
                return r
            except Exception as exc:
                reader_errors.append(f"{proxy_url}: {exc}")
        last_error = RuntimeError(
            f"direct fetch failed ({last_error}); reader fallbacks failed: " + " | ".join(reader_errors)
        )

    try:
        relayed = relay_fetch(url)
        if relayed is not None:
            print(f"Retail-Relay erfolgreich: {url}")
            return relayed
    except Exception as exc:
        last_error = RuntimeError(f"{last_error}; retail relay failed: {exc}")

    raise last_error


def discovery_links_from_markdown(text):
    found = []
    for label, href in re.findall(r"\[([^\]]{0,300})\]\((https?://[^)\s]+|/[^)\s]+)\)", text):
        found.append((href, normalized_text(label)))
    for href in re.findall(r"https?://[^\s)<>]+(?:/products/|/product/|/product-page/|/p/)[^\s)<>]+", text, re.I):
        found.append((href, ""))
    return found


def discover_product_links(shop, known_product_urls=None):
    discovery_paths = [shop["discovery"]]
    page_count = int(shop.get("discovery_pages", 1))
    if page_count > 1:
        # The configured discovery URL is already page 1. Do not fetch it
        # twice as "?page=1"; continue with page 2..N instead.
        sep = "&" if "?" in shop["discovery"] else "?"
        discovery_paths.extend(
            f'{shop["discovery"]}{sep}page={page}'
            for page in range(2, page_count + 1)
        )

    links = {}
    last_url = None
    last_error = None

    # Persistently retain previously discovered product URLs. This lets us
    # keep checking known products even when a shop blocks discovery endpoints.
    known_product_urls = known_product_urls or []
    for known_url in known_product_urls:
        if urlparse(known_url).netloc != urlparse(shop["base"]).netloc:
            continue
        known_path = urlparse(known_url).path.lower()
        if is_asset_url(known_url):
            continue
        if any(marker in known_path for marker in ("/products/", "/product/", "/product-page/", "/p/")):
            links.setdefault(known_url.split("?")[0].split("#")[0], "")
    known_link_count = len(links)
    dynamic_link_count = 0
    discovery_started = time.monotonic()
    discovery_timeout = int(shop.get("discovery_timeout", 0))

    for discovery_path in discovery_paths:
        if discovery_timeout and time.monotonic() - discovery_started >= discovery_timeout:
            print(f"Discovery-Zeitlimit ({discovery_timeout}s) erreicht – verwende bisher gefundene Links")
            break

        discovery_url = urljoin(shop["base"], discovery_path)
        last_url = discovery_url
        try:
            response = fetch(discovery_url, reader_fallback=shop.get("reader_fallback", False))
        except Exception as exc:
            last_error = exc
            continue

        soup = BeautifulSoup(response.text, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if is_asset_url(href):
                continue
            href_lower = href.lower()
            label = normalized_text(a.get_text(" ", strip=True))
            is_product_url = (
                "/products/" in href_lower
                or "/product/" in href_lower
                or "/product-page/" in href_lower
                or "/p/" in href_lower
            )
            is_30th_url = "30th-celebration" in href_lower or "30th-anniversary" in href_lower
            is_30th_label = bool(re.search(r"\b30th\b", label.lower()))

            if shop.get("broad_discovery"):
                if not is_product_url:
                    continue
                if shop.get("discovery_keyword_filter") and not (is_30th_label or is_30th_url):
                    continue
            elif not ((is_product_url and (is_30th_label or is_30th_url)) or is_30th_url):
                continue

            url = urljoin(discovery_url, href).split("?")[0].split("#")[0]
            if urlparse(url).netloc != urlparse(shop["base"]).netloc:
                continue
            before = len(links)
            links.setdefault(url, label)
            if len(links) > before:
                dynamic_link_count += 1

        if getattr(response, "_reader_fallback", False):
            for href, label in discovery_links_from_markdown(response.text):
                if is_asset_url(href):
                    continue
                href_lower = href.lower()
                label_lower = label.lower()
                is_product_url = any(marker in href_lower for marker in ("/products/", "/product/", "/product-page/", "/p/"))
                is_30th_url = "30th-celebration" in href_lower or "30th-anniversary" in href_lower
                is_30th_label = bool(re.search(r"\b30th\b", label_lower))
                if not is_product_url:
                    continue
                if shop.get("broad_discovery"):
                    if shop.get("discovery_keyword_filter") and not (is_30th_label or is_30th_url):
                        continue
                elif not (is_30th_label or is_30th_url):
                    continue
                href = normalize_reader_link(href, shop["base"])
                url = urljoin(discovery_url, href).split("?")[0].split("#")[0]
                if urlparse(url).netloc == urlparse(shop["base"]).netloc:
                    before = len(links)
                    links.setdefault(url, label)
                    if len(links) > before:
                        dynamic_link_count += 1

        for link in soup.find_all("link", href=True):
            href = link.get("href", "")
            if is_asset_url(href):
                continue
            if "/products/" in href or "/p/" in href:
                url = urljoin(discovery_url, href).split("?")[0]
                if urlparse(url).netloc == urlparse(shop["base"]).netloc:
                    before = len(links)
                    links.setdefault(url, "")
                    if len(links) > before:
                        dynamic_link_count += 1

    # Known URLs must not suppress discovery fallbacks. If the live collection/search
    # yielded no fresh links, still probe lightweight public catalog/sitemap endpoints
    # so newly added 30th products can be discovered on blocked shops.
    if dynamic_link_count == 0:
        for fallback in shop.get("fallback_discoveries", []):
            fallback_url = urljoin(shop["base"], fallback)
            try:
                response = fetch(fallback_url, reader_fallback=shop.get("reader_fallback", False))
                content_type = response.headers.get("Content-Type", "").lower()

                # Shopify product sitemaps contain <loc> entries rather than
                # anchors. Parse those explicitly and only keep 30th URLs.
                if fallback.lower().endswith(".xml") or "xml" in content_type:
                    # Do not require lxml/xml parsers on the GitHub runner.
                    # AllOrigins and some shop proxies can also return an XML
                    # content-type for a sitemap. Extract <loc> values directly.
                    for href in re.findall(r"<loc[^>]*>\s*(.*?)\s*</loc>", response.text, re.I | re.S):
                        href = normalized_text(re.sub(r"<[^>]+>", "", href))
                        if is_asset_url(href):
                            continue
                        href_lower = href.lower()
                        if not any(x in href_lower for x in ("/products/", "/product/", "/product-page/", "/p/")):
                            continue
                        if not ("30th-celebration" in href_lower or "30th-anniversary" in href_lower or re.search(r"\b30th\b", href_lower)):
                            continue
                        url = urljoin(fallback_url, href).split("?")[0].split("#")[0]
                        if urlparse(url).netloc == urlparse(shop["base"]).netloc:
                            links.setdefault(url, "")

                # Shopify's /products.json exposes title/handle and product
                # URLs even when the rendered collection has no product anchors.
                elif fallback.lower().endswith(".json") or "json" in content_type:
                    try:
                        data = response.json()
                    except Exception:
                        data = {}
                    for item in data.get("products", []) if isinstance(data, dict) else []:
                        title = normalized_text(item.get("title", ""))
                        handle = normalized_text(item.get("handle", ""))
                        context = f"{title} {handle}".lower()
                        if not re.search(r"\b30th\b|30th-celebration|30th-anniversary", context):
                            continue
                        if handle:
                            url = urljoin(fallback_url, f"/products/{handle}").split("?")[0].split("#")[0]
                            if urlparse(url).netloc == urlparse(shop["base"]).netloc:
                                links.setdefault(url, title)
                                CATALOG_PRODUCTS[url] = item

                else:
                    soup = BeautifulSoup(response.text, "html.parser")
                    for a in soup.find_all("a", href=True):
                        href = a["href"]
                        if is_asset_url(href):
                            continue
                        href_lower = href.lower()
                        label = normalized_text(a.get_text(" ", strip=True))
                        if not any(x in href_lower for x in ("/products/", "/product/", "/product-page/", "/p/")):
                            continue
                        if not ("30th-celebration" in href_lower or "30th-anniversary" in href_lower or re.search(r"\b30th\b", label.lower())):
                            continue
                        url = urljoin(fallback_url, href).split("?")[0].split("#")[0]
                        if urlparse(url).netloc == urlparse(shop["base"]).netloc:
                            links.setdefault(url, label)
                # Stop after a fallback actually contributed something new; preloaded
                # known URLs alone are not evidence that this fallback succeeded.
                if len(links) > known_link_count:
                    break
            except Exception as exc:
                last_error = exc

    # Some Shopify stores protect collection/search endpoints with HTTP 423
    # while individual product pages remain reachable. Keep a small safety net
    # of currently confirmed 30th product URLs for such shops. Dynamic
    # collection discovery remains the primary path, so new products are still
    # discovered automatically whenever the catalog endpoint is accessible.
    if not links:
        for product_path in shop.get("fallback_product_urls", []):
            product_url = urljoin(shop["base"], product_path).split("?")[0].split("#")[0]
            try:
                response = fetch(product_url, attempts=2, reader_fallback=shop.get("reader_fallback", False))
                soup = BeautifulSoup(response.text, "html.parser")
                title_tag = soup.find("h1")
                label = normalized_text(title_tag.get_text(" ", strip=True) if title_tag else "")
                if label:
                    links.setdefault(product_url, label)
            except Exception as exc:
                last_error = exc

    if not links:
        if shop.get("allow_empty"):
            return {}
        if last_error:
            raise last_error
        raise RuntimeError(f"Keine Produktlinks auf {last_url}")

    return links


def catalog_product_state(shop, url, link_title):
    item = CATALOG_PRODUCTS.get(url)
    if not isinstance(item, dict):
        return None

    title = normalized_text(item.get("title") or link_title)
    variants = item.get("variants") or []
    if not variants:
        return None

    option_names = item.get("options") or []
    english_variants = []
    for v in variants:
        context = variant_language(v, option_names)
        if not is_excluded_language(context) and is_english_context(context):
            english_variants.append(v)

    if not english_variants:
        if not product_is_relevant(title, title, shop, url):
            return None
        english_variants = variants

    available = [v for v in english_variants if v.get("available") is True]
    preorder = any(x in title.lower() for x in PREORDER_MARKERS)

    if available:
        state = "IN_STOCK"
        variant_text = " ".join(variant_language(v, option_names) for v in available).lower()
        if any(x in variant_text for x in LOW_STOCK_MARKERS):
            state = "LOW_STOCK"
    else:
        state = "PREORDER" if preorder else "OUT_OF_STOCK"

    price = ""
    for v in english_variants:
        if v.get("price") is not None:
            price = str(v["price"])
            break

    return {
        "shop": shop["name"],
        "shop_id": shop["id"],
        "title": title,
        "url": url,
        "state": state,
        "available": state in {"IN_STOCK", "LOW_STOCK"},
        "price": price,
    }


def parse_json_ld(soup):
    data = []
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text()
        if not raw:
            continue
        try:
            parsed = json.loads(raw)
            data.extend(parsed if isinstance(parsed, list) else [parsed])
        except Exception:
            continue
    return data


def extract_price(soup, html):
    meta = soup.find("meta", property="product:price:amount")
    if meta and meta.get("content"):
        return normalized_text(meta["content"])
    for key in ("price", "priceAmount"):
        m = re.search(rf'"{key}"\s*:\s*"?(\d+[.,]\d{{1,2}})', html, re.I)
        if m:
            return m.group(1).replace(",", ".")
    for obj in parse_json_ld(soup):
        if isinstance(obj, dict):
            offers = obj.get("offers")
            if isinstance(offers, dict) and offers.get("price") is not None:
                return str(offers["price"])
    return ""


def availability_from_text(text):
    lower = normalized_text(text).lower()
    if any(x in lower for x in COMING_SOON_MARKERS):
        return "COMING_SOON"
    if any(x in lower for x in STOCK_FALSE):
        return "OUT_OF_STOCK"
    if any(x in lower for x in LOW_STOCK_MARKERS):
        return "LOW_STOCK"
    if any(x in lower for x in PREORDER_MARKERS):
        return "PREORDER"
    if any(x in lower for x in STOCK_TRUE):
        return "IN_STOCK"
    return "UNKNOWN"


def product_detail_text(soup):
    candidates = []
    for selector in ("main", "article", "[role='main']", ".product", ".product-detail", ".product-page"):
        for node in soup.select(selector):
            text = normalized_text(node.get_text(" ", strip=True))
            if text and len(text) < 12000:
                candidates.append(text)
    if candidates:
        return min(candidates, key=len)
    return normalized_text(soup.get_text(" ", strip=True))


def variant_language(variant, option_names):
    parts = []
    for key in ("title", "name", "public_title", "option1", "option2", "option3"):
        if variant.get(key):
            parts.append(str(variant[key]))
    # Shopify exposes option names separately from option values. The names
    # (e.g. "Language") are not evidence of a language; the corresponding
    # option1/2/3 values are.
    if isinstance(option_names, list):
        for idx, option in enumerate(option_names[:3], start=1):
            if isinstance(option, dict):
                name = option.get("name") or option.get("label") or ""
            else:
                name = str(option or "")
            value = variant.get(f"option{idx}")
            if name and value:
                parts.append(f"{name}: {value}")
    return " ".join(parts)


def shopify_variant_state(url, page_html, soup, shop, product_obj=None):
    # Only Shopify product URLs expose the public <product>.js endpoint. The
    # old implementation tried it for every retailer/product, which doubled
    # requests and added retries on non-Shopify stores.
    if product_obj is None:
        if "/products/" not in urlparse(url).path.lower():
            return None
        product_js = url.rstrip("/") + ".js"
        try:
            r = fetch(product_js, attempts=1)
            obj = r.json()
        except Exception:
            return None
    else:
        obj = product_obj

    title = normalized_text(obj.get("title") or soup.find("h1").get_text(" ", strip=True) if soup.find("h1") else "")
    page_text = normalized_text(soup.get_text(" ", strip=True))
    option_names = obj.get("options") or []
    variants = obj.get("variants") or []

    english_variants = []
    for v in variants:
        context = variant_language(v, option_names)
        excluded = is_excluded_language(context)
        english = is_english_context(context)
        if not excluded and english:
            english_variants.append(v)

    if not english_variants:
        if not shop.get("assume_english") and not product_is_relevant(title, page_text, shop, url):
            return None
        english_variants = variants

    available = [v for v in english_variants if v.get("available") is True]
    lower_page = page_text.lower()
    coming_soon = any(x in lower_page for x in COMING_SOON_MARKERS)
    preorder = "preorder" in lower_page or "pre-order" in lower_page or "vorbestell" in lower_page
    state = "COMING_SOON" if coming_soon else ("IN_STOCK" if available else ("PREORDER" if preorder else "OUT_OF_STOCK"))

    if available:
        variant_text = " ".join(variant_language(v, []) for v in available).lower()
        if any(x in variant_text for x in LOW_STOCK_MARKERS):
            state = "LOW_STOCK"

    price = ""
    for v in english_variants:
        if v.get("price") is not None:
            price = str(v["price"])
            break
    return state, title, price


def inspect_listing_product(shop, url, link_title, listing_text):
    title = normalized_text(link_title)
    text = normalized_text(listing_text)
    if not title and shop.get("id") == "spellenhuis":
        slug = urlparse(url).path.rstrip("/").split("/")[-1]
        title = normalized_text(slug.replace("-", " "))

    if not product_is_relevant(title, text, shop, url) and shop.get("id") != "spellenhuis":
        return None
    if is_excluded_language(title + " " + url):
        return None
    # Spellenhuis exposes 30th products on category/listing pages, but its
    # cards do not repeat the product-page language field. For 30th products,
    # accept the listing unless the title explicitly marks another language.
    if shop.get("id") == "spellenhuis" and ("30th" in title.lower() or "30th" in url.lower()):
        english_listing = True
    else:
        english_listing = product_is_relevant(title, text, shop, url)
    if not english_listing:
        return None

    lower = text.lower()
    if any(x in lower for x in COMING_SOON_MARKERS):
        state = "COMING_SOON"
    elif any(x in lower for x in PREORDER_MARKERS):
        state = "PREORDER"
    elif any(x in lower for x in LOW_STOCK_MARKERS):
        state = "LOW_STOCK"
    elif any(x in lower for x in STOCK_FALSE):
        state = "OUT_OF_STOCK"
    elif any(x in lower for x in STOCK_TRUE):
        state = "IN_STOCK"
    else:
        state = "UNKNOWN"
    price = ""
    m = re.search(r"(?:€|EUR)\s*([0-9]+[.,][0-9]{1,2})", text, re.I)
    if not m:
        m = re.search(r"([0-9]+[.,][0-9]{1,2})\s*(?:€|EUR)", text, re.I)
    if m:
        price = m.group(1).replace(",", ".")
    return {
        "shop": shop["name"],
        "shop_id": shop["id"],
        "title": title,
        "url": url,
        "state": state,
        "available": state in {"IN_STOCK", "LOW_STOCK"},
        "price": price,
    }


def shopify_fast_product(shop, url, link_title, obj):
    """Resolve confident Shopify states from the public product JSON alone.

    We only short-circuit when language, target family and stock state are
    unambiguous. Ambiguous sold-out/coming-soon products still use the HTML
    page so no existing state detail is lost.
    """
    if not isinstance(obj, dict):
        return None

    title = normalized_text(obj.get("title") or link_title)
    product_context = f"{title} {url}".lower()
    if not any(term in product_context for term in ("30th celebration", "30th-celebration", "30th anniversary")):
        return None
    if is_excluded_language(f"{title} {url}"):
        return None

    variants = obj.get("variants") or []
    if not variants:
        return None
    option_names = obj.get("options") or []

    english_variants = []
    for variant in variants:
        context = variant_language(variant, option_names)
        if not is_excluded_language(context) and is_english_context(context):
            english_variants.append(variant)

    if not english_variants:
        lower_url = url.lower()
        if shop.get("assume_english") or "/en/" in lower_url or lower_url.startswith("https://en.") or is_english_context(title):
            english_variants = variants
        else:
            return None

    available = [variant for variant in english_variants if variant.get("available") is True]
    if available:
        state = "IN_STOCK"
        variant_text = " ".join(variant_language(variant, []) for variant in available).lower()
        if any(marker in variant_text for marker in LOW_STOCK_MARKERS):
            state = "LOW_STOCK"
    elif any(marker in title.lower() for marker in PREORDER_MARKERS):
        state = "PREORDER"
    else:
        # HTML may distinguish sold out from coming soon/preorder.
        return None

    price = ""
    for variant in english_variants:
        if variant.get("price") is not None:
            price = str(variant["price"])
            break

    return {
        "shop": shop["name"],
        "shop_id": shop["id"],
        "title": title,
        "url": url,
        "state": state,
        "available": state in {"IN_STOCK", "LOW_STOCK"},
        "price": price,
    }


def inspect_product(shop, url, link_title):
    # Shopify exposes title/variant/availability as lightweight JSON. Probe it
    # first for real /products/ URLs; confident states avoid the much heavier
    # HTML request. If it is ambiguous, reuse the same JSON after fetching HTML
    # instead of requesting the .js endpoint a second time.
    shopify_obj = None
    if "/products/" in urlparse(url).path.lower():
        try:
            r = fetch(url.rstrip("/") + ".js", attempts=1)
            candidate = r.json()
            if isinstance(candidate, dict):
                shopify_obj = candidate
                fast_product = shopify_fast_product(shop, url, link_title, candidate)
                if fast_product:
                    return fast_product
        except Exception:
            shopify_obj = None

    response = fetch(url, reader_fallback=shop.get("reader_fallback", False))
    soup = BeautifulSoup(response.text, "html.parser")
    title_tag = soup.find("h1")
    title = normalized_text(title_tag.get_text(" ", strip=True) if title_tag else link_title)
    page_text = normalized_text(soup.get_text(" ", strip=True))
    detail_text = product_detail_text(soup)

    relevant = product_is_relevant(title, detail_text, shop, url)
    # Relevance is a hard gate. A shop-wide "assume English" setting must
    # never turn unrelated TCG products into 30th alerts.
    if not relevant:
        return None

    state_data = shopify_variant_state(url, response.text, soup, shop, product_obj=shopify_obj)

    if state_data:
        state, title, price = state_data
        # Card-Corner can expose stale variant availability. Prefer explicit
        # product-page sold-out/coming-soon markers for this JTL-Shop.
        if shop.get("id") in {"cardcorner", "rubygator"}:
            detail_state = availability_from_text(detail_text)
            if detail_state in {"OUT_OF_STOCK", "COMING_SOON"}:
                state = detail_state
    else:
        state = availability_from_text(detail_text)
        price = extract_price(soup, response.text)

    # Only reject an explicit non-English language in the product title/URL or
    # an explicit language specification, not unrelated shop navigation.
    # Language filters elsewhere on the page must never invalidate an
    # explicitly English shop/product. Only reject an explicit language marker
    # attached to the product title/URL. For mixed-language shops, the relevance
    # check above already requires English evidence.
    if is_excluded_language(f"{title} {url}"):
        return None

    return {
        "shop": shop["name"],
        "shop_id": shop["id"],
        "title": title or link_title,
        "url": url,
        "state": state,
        "available": state in {"IN_STOCK", "LOW_STOCK"},
        "price": price,
    }


def format_message(product, transition):
    price = f"\nPreis: {product['price']} €" if product.get("price") else ""
    return (
        f"{product['shop']}\n"
        f"{product['title']}\n"
        f"Sprache: ENGLISH\n"
        f"Status: {product['state']}{price}\n\n"
        f"{transition}\n\n"
        f"{product['url']}"
    )


def process_shop(shop, shop_old, known_product_urls=None):
    """Check one shop independently so slow shops cannot block the others."""
    shop_products = {}
    try:
        if RUN_DEADLINE is not None and time.monotonic() >= RUN_DEADLINE:
            raise TimeoutError("globales Laufzeitlimit erreicht")

        print(f"\n=== {shop['name']} ===")
        links = discover_product_links(shop, known_product_urls=known_product_urls)
        print(f"{len(links)} Produktlinks gefunden")

        if len(links) < 1:
            if shop.get("allow_empty"):
                print("Leere Produktsuche bei allow_empty=True – Shop wird als erreichbar gewertet")
            else:
                raise RuntimeError("verdächtig leere Produktsuche")

        if shop.get("listing_only"):
            discovery_url = urljoin(shop["base"], shop["discovery"])
            listing_response = fetch(discovery_url, reader_fallback=shop.get("reader_fallback", False))
            listing_soup = BeautifulSoup(listing_response.text, "html.parser")
            for url, link_title in links.items():
                anchor = None
                target_path = urlparse(url).path.rstrip("/")
                for candidate in listing_soup.find_all("a", href=True):
                    candidate_url = urljoin(discovery_url, candidate["href"]).split("?")[0].split("#")[0]
                    if urlparse(candidate_url).path.rstrip("/") == target_path:
                        anchor = candidate
                        break
                if not anchor:
                    continue
                container = anchor
                for _ in range(6):
                    parent = container.parent
                    if parent is None:
                        break
                    parent_text = normalized_text(parent.get_text(" ", strip=True))
                    if len(parent_text) <= 1200:
                        container = parent
                    else:
                        break
                product = inspect_listing_product(shop, url, link_title, container.get_text(" ", strip=True))
                if product:
                    shop_products[url] = product
        else:
            max_workers = int(shop.get("max_workers", 6))
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {
                    executor.submit(inspect_product, shop, url, link_title): (url, link_title)
                    for url, link_title in links.items()
                }
                for future in as_completed(futures):
                    url, link_title = futures[future]
                    try:
                        product = future.result()
                        if product:
                            shop_products[url] = product
                    except Exception as exc:
                        # If a Shopify product page is WAF-blocked but the public
                        # catalog endpoint supplied structured product/variant data,
                        # use that data instead of failing the product completely.
                        product = catalog_product_state(shop, url, link_title)
                        if product:
                            shop_products[url] = product
                            print(f"Katalog-Fallback {url}: Produktseite blockiert ({exc})")
                        else:
                            print(f"Produktfehler {url}: {exc}")

        if not shop_products and not shop.get("allow_empty"):
            raise RuntimeError("Keine relevanten englischen 30th-Produkte erkannt")

        return {
            "shop_id": shop["id"],
            "name": shop["name"],
            "base": shop["base"],
            "products": shop_products,
            "successful": True,
            "recovered": shop_old.get("ok") is False and shop_old.get("failures", 0) >= 3,
            "status": {
                "name": shop["name"],
                "failures": 0,
                "ok": True,
                "last_success": int(time.time()),
                "product_count": len(shop_products),
            },
        }
    except Exception as exc:
        failures = int(shop_old.get("failures", 0)) + 1
        print(f"SHOP-FEHLER ({failures}): {exc}")
        return {
            "shop_id": shop["id"],
            "name": shop["name"],
            "base": shop["base"],
            "products": {},
            "successful": False,
            "recovered": False,
            "status": {
                "name": shop["name"],
                "failures": failures,
                "ok": False,
                "last_error": str(exc),
                "last_failure": int(time.time()),
                "product_count": shop_old.get("product_count", 0),
            },
        }


def main():
    global RUN_DEADLINE
    RUN_DEADLINE = time.monotonic() + int(os.environ.get("MONITOR_MAX_SECONDS", "270"))
    old = load_status()
    old_products = old.get("products", {})
    old_shops = old.get("shops", {})
    current = {}
    notifications = []
    successful_shop_count = 0
    recovered_shop_ids = set()
    successful_shop_ids = set()

    # Run shops concurrently. This is the main runtime improvement: one
    # blocked shop no longer delays every shop behind it.
    shop_workers = max(1, min(int(os.environ.get("SHOP_WORKERS", "16")), len(SHOPS)))
    results = []
    known_urls_by_shop = {}
    for url, product in old_products.items():
        shop_id = product.get("shop_id")
        if shop_id:
            known_urls_by_shop.setdefault(shop_id, []).append(url)

    with ThreadPoolExecutor(max_workers=shop_workers) as executor:
        futures = {
            executor.submit(
                process_shop,
                shop,
                old_shops.get(shop["id"], {}),
                known_urls_by_shop.get(shop["id"], []),
            ): shop
            for shop in SHOPS
        }
        for future in as_completed(futures):
            results.append(future.result())

    # Keep log/status processing deterministic even though network work was parallel.
    order = {shop["id"]: i for i, shop in enumerate(SHOPS)}
    results.sort(key=lambda result: order.get(result["shop_id"], len(SHOPS)))

    for result in results:
        old_shops[result["shop_id"]] = result["status"]
        if result["successful"]:
            successful_shop_count += 1
            successful_shop_ids.add(result["shop_id"])
            current.update(result["products"])
            if result["recovered"]:
                recovered_shop_ids.add(result["shop_id"])
                notifications.append((
                    "✅ Pokémon Monitor: Shop wieder erreichbar",
                    f"{result['name']} ist wieder erreichbar.\nProdukte erkannt: {len(result['products'])}",
                    result["base"],
                ))
        elif result["status"]["failures"] == 3:
            notifications.append((
                "⚠️ Pokémon Monitor: Shop-Fehler",
                f"{result['name']} konnte 3 Läufe hintereinander nicht geprüft werden.\nFehler: {result['status'].get('last_error', '')}",
                result["base"],
            ))

    if successful_shop_count == 0:
        raise RuntimeError("Kein Shop konnte erfolgreich geprüft werden")

    # Preserve previous products only for shops that actually failed.
    for url, old_product in old_products.items():
        if old_product.get("shop_id") not in successful_shop_ids:
            current.setdefault(url, old_product)

    if not old_products:
        save_status({"products": current, "shops": old_shops, "version": 3})
        print(f"Erster Lauf: {len(current)} englische Produkte gespeichert.")
        return

    for url, product in current.items():
        previous = old_products.get(url)
        if previous is None:
            if product.get("shop_id") in recovered_shop_ids:
                continue
            if product["state"] in {"IN_STOCK", "LOW_STOCK"}:
                notifications.append((
                    "🆕🚨 Neues 30th Celebration Produkt",
                    format_message(product, "NEUES PRODUKT – JETZT BESTELLBAR"),
                    product["url"],
                ))
            continue

        old_state = previous.get("state")
        new_state = product.get("state")
        restock = old_state in {"OUT_OF_STOCK", "UNKNOWN", "PREORDER", "COMING_SOON"} and new_state in {"IN_STOCK", "LOW_STOCK"}
        if restock:
            notifications.append((
                "🚨 30th Celebration RESTOCK!",
                format_message(product, "RESTOCK / VORBESTELLUNG JETZT BESTELLBAR"),
                product["url"],
            ))

    seen = set()
    for title, message, click_url in notifications:
        key = (click_url, title)
        if key in seen:
            continue
        seen.add(key)
        try:
            send_ntfy(title, message, click_url)
            print("NTFY:", title, click_url)
        except Exception as exc:
            print("NTFY-Fehler:", exc)

    save_status({"products": current, "shops": old_shops, "version": 3})
    print(f"Fertig. Shops OK: {successful_shop_count}/{len(SHOPS)}")
    print(f"Produkte: {len(current)} | Benachrichtigungen: {len(seen)}")

# Public self-reference used by the internal compatibility layers.
monitor = _sys.modules[__name__]

def _install_prospects_layer():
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

    return _types.SimpleNamespace(**locals())

_prospects_layer = _install_prospects_layer()
del _install_prospects_layer

def _install_discovery_layer():
    monitor = _sys.modules[__name__]

    import json
    import re
    from urllib.parse import urljoin, urlparse

    from bs4 import BeautifulSoup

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

    return _types.SimpleNamespace(**locals())

_discovery_layer = _install_discovery_layer()
del _install_discovery_layer

def _install_fallbacks_layer():
    discovery = _discovery_layer

    import builtins
    import json
    import os
    import re
    import threading
    from urllib.parse import quote, urljoin, urlparse

    monitor = discovery.monitor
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
                        discovery.WC_CATALOG[url] = item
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
            product = discovery.shopify_item_to_product(shop, url, item, link_title)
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
            product = discovery.inspect_catchyourcards_fallback(shop, url, link_title)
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

    return _types.SimpleNamespace(**locals())

_fallbacks_layer = _install_fallbacks_layer()
del _install_fallbacks_layer

def _install_retail_layer():
    german_prospects = _prospects_layer
    fallbacks = _fallbacks_layer

    import os
    import re
    from urllib.parse import urljoin, urlparse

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

    return _types.SimpleNamespace(**locals())

_retail_layer = _install_retail_layer()
del _install_retail_layer

def _install_runtime_layer():
    retail = _retail_layer

    import os

    monitor = retail.monitor
    BLOCKED = set(retail.BLOCKED)
    DEGRADED_PROSPECT_IDS = set(retail.DEGRADED_PROSPECT_IDS)
    PROSPECT_IDS = set(retail.PROSPECT_IDS)
    ALL_CONFIGURED_SHOP_IDS = {shop["id"] for shop in monitor.SHOPS}


    def _canonical_product_url(url):
        return retail.fallbacks.clean_url(url)


    def _apply_mode(mode):
        if mode == "main":
            skipped = BLOCKED | DEGRADED_PROSPECT_IDS
            monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop["id"] not in skipped]
            label = "stabil"
        elif mode == "blocked":
            sentinel_id = "cardsrfun"
            retry_ids = BLOCKED | DEGRADED_PROSPECT_IDS | {sentinel_id}
            monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop["id"] in retry_ids]
            label = "degraded"
        else:
            label = "vollständig"

        prospect_count = sum(1 for shop in monitor.SHOPS if shop["id"] in PROSPECT_IDS)
        print(f"Monitor-Modus: {label} – {len(monitor.SHOPS)} Shops, davon {prospect_count} Prospect-Shops")

    return _types.SimpleNamespace(**locals())

_runtime_layer = _install_runtime_layer()
del _install_runtime_layer

# Small public API consumed by monitor.py.
_apply_mode = _runtime_layer._apply_mode
_canonical_product_url = _runtime_layer._canonical_product_url
ALL_CONFIGURED_SHOP_IDS = _runtime_layer.ALL_CONFIGURED_SHOP_IDS
