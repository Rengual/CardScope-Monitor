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
            r = get_session().get(url, timeout=(5, 12))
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
        proxy_limit = int(os.environ.get("READER_PROXY_LIMIT", "2"))
        for proxy_url in reader_proxy_urls(url)[:max(1, proxy_limit)]:
            try:
                if RUN_DEADLINE is not None and time.monotonic() >= RUN_DEADLINE:
                    raise TimeoutError("globales Laufzeitlimit erreicht")
                r = get_session().get(proxy_url, timeout=(5, 10))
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


def shopify_variant_state(url, page_html, soup, shop):
    product_js = url.rstrip("/") + ".js"
    try:
        r = fetch(product_js, attempts=2)
        obj = r.json()
    except Exception:
        return None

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


def inspect_product(shop, url, link_title):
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

    state_data = shopify_variant_state(url, response.text, soup, shop)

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
    shop_workers = max(1, min(int(os.environ.get("SHOP_WORKERS", "8")), len(SHOPS)))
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


if __name__ == "__main__":
    main()
