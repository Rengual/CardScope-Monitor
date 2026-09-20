import re
import unicodedata
from collections import Counter
from copy import deepcopy
from urllib.parse import urlsplit, urlunsplit

CATALOG_VERSION = 4
SET_ID = "pokemon-30th-anniversary"
SET_NAME = "Pokémon 30th Anniversary"

NON_POKEMON_MARKERS = (
    "spider man", "spider-man", "marvel", "magic the gathering", "mtg",
    "yu-gi-oh", "yugioh", "one piece", "lorcana", "star wars",
    "dragon ball", "digimon", "flesh and blood", "fab tcg",
)

TYPE_RULES = (
    ("ELITE_TRAINER_BOX", (r"\belite[ -]?trainer[ -]?box\b", r"\betb\b", r"\btop[ -]?trainer[ -]?box\b")),
    ("ULTRA_PREMIUM_COLLECTION", (
        r"\bultra[ -]?premium[ -]?collection\b", r"\bultra[ -]?premium[ -]?kollektionen?\b", r"\bupc\b",
    )),
    ("BOOSTER_BUNDLE", (r"\bbooster[ -]?bundles?(?:[ -]?box)?\b", r"\bbundle[ -]?booster\b")),
    ("BOOSTER_BOX", (r"\bbooster[ -]?(?:box|display)\b", r"\bdisplay[ -]?box\b")),
    ("MINI_TIN", (r"\bmini[ -]?tins?\b",)),
    ("EX_BOX", (r"\bex[ -]?box\b",)),
    ("BATTLE_DECK", (r"\bbattle[ -]?deck\b",)),
    ("TIN", (r"\btin\b",)),
    ("BLISTER", (r"\bblister\b",)),
    ("BOOSTER_PACK", (r"\bbooster[ -]?packs?\b", r"\bsingle[ -]?booster\b", r"\bbooster\b")),
    ("PREMIUM_COLLECTION", (r"\bpremium[ -]?collection\b", r"\bpremium[ -]?kollektionen?\b")),
    ("COLLECTION", (
        r"\bcollection(?:[ -]?box)?\b", r"\bkollektionen?\b",
        r"\b(?:poster|binder|figure|tech[ -]?sticker)[ -]?box\b",
    )),
    ("CARD_SET", (r"\bfirst[ -]?partner[ -]?card[ -]?set\b", r"\bcard[ -]?set\b")),
    ("MULTI_PACK", (r"\b[2-9]\s*[ -]?pack\b",)),
    ("BUNDLE", (r"\bbundle\b",)),
)

TYPE_LABELS = {
    "ELITE_TRAINER_BOX": "Elite Trainer Box",
    "ULTRA_PREMIUM_COLLECTION": "Ultra-Premium Collection",
    "BOOSTER_BUNDLE": "Booster Bundle",
    "BOOSTER_BOX": "Booster Box / Display",
    "BOOSTER_PACK": "Booster Pack",
    "MINI_TIN": "Mini Tin",
    "EX_BOX": "ex Box",
    "BATTLE_DECK": "Battle Deck",
    "TIN": "Tin",
    "BLISTER": "Blister",
    "PREMIUM_COLLECTION": "Premium Collection",
    "COLLECTION": "Collection",
    "CARD_SET": "Card Set",
    "MULTI_PACK": "Multi-Pack",
    "BUNDLE": "Bundle",
    "OTHER": "Sonstiges",
}

TYPE_TOKEN_PATTERNS = {
    "ELITE_TRAINER_BOX": (r"\belite[ -]?trainer[ -]?box\b", r"\betb\b", r"\btop[ -]?trainer[ -]?box\b"),
    "ULTRA_PREMIUM_COLLECTION": (
        r"\bultra[ -]?premium[ -]?collection\b", r"\bultra[ -]?premium[ -]?kollektionen?\b", r"\bupc\b",
    ),
    "BOOSTER_BUNDLE": (
        r"\bbooster[ -]?bundles?(?:[ -]?box)?\b", r"\bbundle[ -]?booster\b", r"\bbundles?\b", r"\bbox\b",
    ),
    "BOOSTER_BOX": (r"\bbooster[ -]?(?:box|display)\b", r"\bdisplay[ -]?box\b"),
    "BOOSTER_PACK": (r"\bbooster[ -]?packs?\b", r"\bsingle[ -]?booster\b", r"\bbooster\b"),
    "MINI_TIN": (r"\bmini[ -]?tins?\b",),
    "EX_BOX": (r"\bex[ -]?box\b",),
    "BATTLE_DECK": (r"\bbattle[ -]?deck\b",),
    "TIN": (r"\btin\b",),
    "BLISTER": (r"\bblister\b",),
    "PREMIUM_COLLECTION": (r"\bpremium[ -]?collection\b", r"\bpremium[ -]?kollektionen?\b"),
    "COLLECTION": (
        r"\bcollection(?:[ -]?box)?\b", r"\bkollektionen?\b",
        r"\b(?:poster|binder|figure|tech[ -]?sticker)[ -]?box\b",
    ),
    "CARD_SET": (r"\bfirst[ -]?partner[ -]?card[ -]?set\b", r"\bcard[ -]?set\b"),
    "MULTI_PACK": (r"\b[2-9]\s*[ -]?pack\b",),
    "BUNDLE": (r"\bbundle\b",),
}

STATE_PRIORITY = {
    "IN_STOCK": 0,
    "LOW_STOCK": 1,
    "PREORDER": 2,
    "COMING_SOON": 3,
    "OUT_OF_STOCK": 4,
    "UNKNOWN": 5,
}


def ascii_text(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(ch for ch in text if not unicodedata.combining(ch)).lower()


def compact_text(value):
    return re.sub(r"\s+", " ", ascii_text(value)).strip()


def contains_non_pokemon_franchise(title, url=""):
    context = compact_text(f"{title} {url}")
    return any(marker in context for marker in NON_POKEMON_MARKERS)


def detect_language(title, url=""):
    # Storefront locale paths (/de/, /nl/, ...) describe the website, not the
    # product language. Bare language codes are therefore read from the title
    # only; full language words may also appear in the product slug.
    title_text = compact_text(title)
    path = compact_text(urlsplit(str(url or "")).path.replace("/", " "))
    context = f"{title_text} {path}"

    if re.search(r"\b(?:english|englisch|engels|anglais|ingles)\b", context):
        return "EN"
    if re.search(r"(?:^|[\s\[(\-])(?:en|eng)(?:$|[\s\])\-])", title_text):
        return "EN"

    language_rules = (
        ("DE", r"\b(?:german|deutsch|duits)\b", r"(?:^|[\s\[(\-])(?:de|ger)(?:$|[\s\])\-])"),
        ("JA", r"\b(?:japanese|japanisch|japans|japonais)\b", r"(?:^|[\s\[(\-])(?:jp|jpn|ja)(?:$|[\s\])\-])"),
        ("FR", r"\b(?:french|francais|franzosisch|frans)\b", r"(?:^|[\s\[(\-])(?:fr|fra)(?:$|[\s\])\-])"),
        ("ES", r"\b(?:spanish|spanisch|espanol|spaans)\b", r"(?:^|[\s\[(\-])es(?:$|[\s\])\-])"),
        ("IT", r"\b(?:italian|italienisch|italiaans)\b", r"(?:^|[\s\[(\-])it(?:$|[\s\])\-])"),
        ("KO", r"\b(?:korean|koreanisch|koreaans)\b", r"(?:^|[\s\[(\-])(?:kr|kor|ko)(?:$|[\s\])\-])"),
        ("ZH", r"\b(?:chinese|chinesisch|chinees)\b", r"(?:^|[\s\[(\-])(?:cn|zh)(?:$|[\s\])\-])"),
        ("PL", r"\b(?:polish|polnisch|pools)\b", r"(?:^|[\s\[(\-])pl(?:$|[\s\])\-])"),
        ("PT", r"\b(?:portuguese|portugiesisch|portugees)\b", r"(?:^|[\s\[(\-])pt(?:$|[\s\])\-])"),
    )
    for code, word_pattern, code_pattern in language_rules:
        if re.search(word_pattern, context, re.I) or re.search(code_pattern, title_text, re.I):
            return code
    return "EN"


def candidate_allowed(title, url="", page_text=""):
    title_url = compact_text(f"{title} {url}")
    if contains_non_pokemon_franchise(title, url):
        return False
    if detect_language(title, url) != "EN":
        return False
    if looks_like_single_card(title):
        return False
    if not re.search(r"\b30(?:th)?\b|30th[- ](?:anniversary|celebration)", title_url):
        page = compact_text(page_text)
        if "30th anniversary" not in page and "30th celebration" not in page:
            return False
    return True


def detect_product_type(title):
    text = compact_text(title)
    for product_type, patterns in TYPE_RULES:
        if any(re.search(pattern, text, re.I) for pattern in patterns):
            return product_type
    return "OTHER"


def looks_like_single_card(title):
    text = compact_text(title)
    collector_number = bool(re.search(r"\b30c\s*[- ]?\d{2,3}\b", text))
    rarity = bool(re.search(
        r"\b(?:common|uncommon|rare|double rare|illustration rare|ultra rare|secret rare|special illustration rare)\b",
        text,
    ))
    return collector_number and rarity and detect_product_type(title) == "OTHER"


def detect_packaging(title):
    text = compact_text(title)
    bulk_box = bool(re.search(
        r"\bbox\s*(?:of\s*)?x?\s*\d{1,3}\s*(?:etbs?|upcs?|bundles?|tins?|packs?)\b",
        text,
    ))
    is_case = bool(re.search(r"\b(?:sealed )?case\b|\bkarton\b|\bmaster case\b", text)) or bulk_box
    quantity = 1

    # The unit/end lookahead is important: "Box 30th Anniversary" is not a
    # 30-unit case.
    quantity_patterns = (
        r"\b(?:case|karton|box)\s*(?:of\s*)?x?\s*(\d{1,3})(?=\s*(?:etbs?|upcs?|boxes?|bundles?|tins?|packs?|units?|pcs?|stuck|stueck)\b|\s*$)",
        r"\bx\s*(\d{1,3})\s*(?:etbs?|upcs?|boxes?|bundles?|tins?|packs?)\b",
        r"\b(\d{1,3})\s*x\s*(?:etbs?|upcs?|boxes?|bundles?|tins?|packs?)\b",
    )
    for pattern in quantity_patterns:
        match = re.search(pattern, text, re.I)
        if match:
            try:
                quantity = max(1, int(match.group(1)))
            except (TypeError, ValueError):
                quantity = 1
            break

    if is_case and quantity == 1:
        quantity = 0
    return ("CASE" if is_case else "SINGLE"), quantity


def collapse_shopify_collection_path(url):
    raw = str(url or "")
    parts = urlsplit(raw)
    path = parts.path
    lower = path.lower()
    marker = "/products/"
    if marker not in lower:
        return raw

    marker_index = lower.index(marker)
    prefix = path[:marker_index]
    handle_path = path[marker_index:]
    locale_match = re.match(r"^/([a-z]{2}(?:-[a-z]{2})?)/", prefix, re.I)
    locale_prefix = f"/{locale_match.group(1)}" if locale_match else ""
    new_path = locale_prefix + handle_path
    return urlunsplit((parts.scheme, parts.netloc, new_path, parts.query, parts.fragment))


def _strip_noise(title, product_type, packaging, quantity):
    text = compact_text(title)
    # Normalize localized product-name words when the product itself has been
    # established as English by the monitor/page metadata.
    text = re.sub(r"\btag\b", " day ", text)
    text = re.sub(r"\bnacht\b", " night ", text)
    text = re.sub(r"\bfigur\b", " figure ", text)
    text = re.sub(r"\bsammelkartenspiel\b", " ", text)

    replacements = (
        (r"\bpokemon(?: tcg)?\b", " "),
        (r"\b30th[- ](?:anniversary|celebrations?)\b", " "),
        (r"\b30(?:th)? anniversary\b", " "),
        (r"\b30\s*(?:years?|jahre)\b", " "),
        (r"\b(?:anniversary|celebrations?)\b", " "),
        (r"\benglish\b|\benglisch\b|\bengels\b|\banglais\b", " "),
        (r"(?:^|\s)[\[(]?(?:en|eng)[\])]?(?:\s|$)", " "),
        (r"\bpre[ -]?order\b|\bpreorder\b|\bvorbestell(?:ung|en)?\b", " "),
        (r"\bcoming soon\b|\bavailable now\b|\bin stock\b", " "),
        (r"\bsealed\b", " "),
    )
    for pattern, replacement in replacements:
        text = re.sub(pattern, replacement, text, flags=re.I)

    for pattern in TYPE_TOKEN_PATTERNS.get(product_type, ()):
        text = re.sub(pattern, " ", text, flags=re.I)

    if packaging == "CASE":
        text = re.sub(r"\b(?:master )?case\b|\bkarton\b", " ", text, flags=re.I)
    if quantity:
        text = re.sub(rf"\bx\s*{quantity}\b|\b{quantity}\s*x\b", " ", text, flags=re.I)

    text = re.sub(r"\b(?:new|neu|release|presale|pre sale|limited|edition)\b", " ", text, flags=re.I)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    tokens = [token for token in text.split() if token not in {"the", "a", "an", "tcg"}]
    return " ".join(tokens).strip()


def _slug(value):
    value = re.sub(r"[^a-z0-9]+", "-", compact_text(value)).strip("-")
    return value or "standard"


def canonical_identity(title, url=""):
    product_type = detect_product_type(title)
    language = detect_language(title, url)
    packaging, quantity = detect_packaging(title)
    core = _strip_noise(title, product_type, packaging, quantity)

    type_slug = product_type.lower().replace("_", "-")
    packaging_slug = packaging.lower()
    quantity_slug = str(quantity) if quantity else "unknown"
    canonical_id = f"p30-{language.lower()}-{type_slug}-{packaging_slug}-{quantity_slug}-{_slug(core)}"

    label = TYPE_LABELS.get(product_type, TYPE_LABELS["OTHER"])
    if core:
        core_label = " ".join(part.upper() if part in {"etb", "upc"} else part.capitalize() for part in core.split())
        if product_type == "OTHER":
            product_label = core_label
        else:
            product_label = f"{label} – {core_label}"
    else:
        product_label = label
    if packaging == "CASE":
        suffix = f"Case ×{quantity}" if quantity else "Case"
        product_label = f"{product_label} ({suffix})"

    return {
        "canonical_id": canonical_id,
        "canonical_title": f"{SET_NAME} – {product_label}",
        "franchise": "POKEMON",
        "set_id": SET_ID,
        "set_name": SET_NAME,
        "language": language,
        "product_type": product_type,
        "packaging": packaging,
        "pack_quantity": quantity,
        "identity_core": core or "standard",
        "sealed": True,
        "catalog_version": CATALOG_VERSION,
    }


def rejection_reason(product):
    if not isinstance(product, dict):
        return "invalid product"
    title = str(product.get("title") or "")
    url = str(product.get("url") or "")
    if contains_non_pokemon_franchise(title, url):
        return "explicit non-Pokémon franchise marker"
    language = detect_language(title, url)
    if language != "EN":
        return f"non-English product language: {language}"
    if looks_like_single_card(title):
        return "single card listing; sealed products only"

    product_type = detect_product_type(title)
    packaging, quantity = detect_packaging(title)
    core = _strip_noise(title, product_type, packaging, quantity)
    if product_type == "OTHER" and (not core or core in {"kopen", "nederland", "kopen nederland"}):
        return "non-product/landing-page title"
    return ""


def enrich_product(product):
    reason = rejection_reason(product)
    if reason:
        return None
    enriched = dict(product)
    enriched.update(canonical_identity(product.get("title", ""), product.get("url", "")))
    return enriched


def _aggregate_state(listings):
    states = [item.get("state", "UNKNOWN") for item in listings]
    if not states:
        return "UNKNOWN"
    return min(states, key=lambda state: STATE_PRIORITY.get(state, 99))


def build_catalog(products):
    grouped = {}
    for url, product in products.items():
        if not isinstance(product, dict):
            continue
        canonical_id = product.get("canonical_id")
        if not canonical_id:
            continue
        grouped.setdefault(canonical_id, []).append((url, product))

    catalog = {}
    for canonical_id, pairs in sorted(grouped.items()):
        listings = []
        states = Counter()
        shops = set()
        for url, product in sorted(pairs, key=lambda pair: (pair[1].get("shop", ""), pair[0])):
            shops.add(product.get("shop_id") or product.get("shop") or "")
            state = product.get("state", "UNKNOWN")
            states[state] += 1
            listings.append({
                "shop_id": product.get("shop_id", ""),
                "shop": product.get("shop", ""),
                "title": product.get("title", ""),
                "url": product.get("url") or url,
                "state": state,
                "price": product.get("price", ""),
                "available": bool(product.get("available")),
            })

        exemplar = pairs[0][1]
        catalog[canonical_id] = {
            "canonical_id": canonical_id,
            "canonical_title": exemplar.get("canonical_title", ""),
            "franchise": "POKEMON",
            "set_id": SET_ID,
            "set_name": SET_NAME,
            "language": exemplar.get("language", "EN"),
            "product_type": exemplar.get("product_type", "OTHER"),
            "packaging": exemplar.get("packaging", "SINGLE"),
            "pack_quantity": exemplar.get("pack_quantity", 1),
            "identity_core": exemplar.get("identity_core", "standard"),
            "sealed": True,
            "listing_count": len(listings),
            "shop_count": len({shop for shop in shops if shop}),
            "aggregate_state": _aggregate_state([item for _, item in pairs]),
            "state_counts": dict(sorted(states.items())),
            "listings": listings,
        }
    return catalog


def enrich_status(status):
    status = deepcopy(status) if isinstance(status, dict) else {}
    source_products = status.get("products", {}) if isinstance(status.get("products"), dict) else {}
    products = {}
    rejected = []

    for url, product in source_products.items():
        reason = rejection_reason(product)
        if reason:
            rejected.append({
                "url": url,
                "shop_id": product.get("shop_id", "") if isinstance(product, dict) else "",
                "title": product.get("title", "") if isinstance(product, dict) else "",
                "reason": reason,
            })
            continue
        enriched = dict(product)
        enriched.update(canonical_identity(product.get("title", ""), product.get("url", "")))
        products[url] = enriched

    shops = status.get("shops", {}) if isinstance(status.get("shops"), dict) else {}
    counts = Counter(product.get("shop_id") for product in products.values() if product.get("shop_id"))
    for shop_id, shop in shops.items():
        if isinstance(shop, dict):
            shop["product_count"] = counts.get(shop_id, 0)

    status["products"] = products
    status["shops"] = shops
    status["catalog"] = build_catalog(products)
    status["catalog_meta"] = {
        "version": CATALOG_VERSION,
        "listings": len(products),
        "canonical_products": len(status["catalog"]),
        "rejected_products": len(rejected),
    }
    status["version"] = max(int(status.get("version", 0) or 0), 5)
    return status, rejected
