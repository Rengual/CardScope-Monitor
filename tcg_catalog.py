"""Multi-franchise sealed-product catalog for CardScope Monitor.

Pokémon keeps its established official-product rules. The two additional
trackers are deliberately narrow: one Lorcana product family and One Piece
PEB-01 only, in English.
"""
import re
from collections import Counter
from copy import deepcopy

import product_catalog as pokemon

CATALOG_VERSION = 1

def _text(value):
    return pokemon.compact_text(str(value or ""))

def _english(text):
    return bool(re.search(r"\b(?:english|englisch|eng|en)\b|\[(?:en|eng)\]", _text(text), re.I))

def _franchise(title, url="", page_text=""):
    context = _text(f"{title} {url} {page_text}")
    if re.search(r"\b(?:one piece|onepiece|peb[- ]?01|premium extra booster)\b", context):
        return "ONE_PIECE"
    if re.search(r"\b(?:disney )?lorcana\b|\binto the inkdark\b|\binto the inklands?\b|\bin die dunkeltinte\b", context):
        return "LORCANA"
    if re.search(r"\bpokemon\b|\bpokémon\b|30th celebration|30th anniversary", context):
        return "POKEMON"
    return ""

def _one_piece_type(context):
    if re.search(r"\b(?:case|master case|karton)\b", context):
        return "CASE"
    if re.search(r"\b(?:display|booster box|box)\b", context):
        return "DISPLAY"
    if re.search(r"\bbooster\s*(?:pack)?\b|\bpack\b", context):
        return "BOOSTER_PACK"
    return ""

def candidate_allowed(title, url="", page_text=""):
    franchise = _franchise(title, url, page_text)
    if franchise == "POKEMON":
        return pokemon.candidate_allowed(title, url=url, page_text=page_text)
    context = _text(f"{title} {url} {page_text}")
    if franchise == "LORCANA":
        if not re.search(r"\b(?:into the inkdark|into the inklands?|in die dunkeltinte)\b", context):
            return False
        if not _english(f"{title} {url} {page_text}"):
            return False
        # Lorcana tracking is intentionally limited to the English
        # Collector Booster product family. Exclude regular boosters,
        # Illumineer's Troves, prerelease kits and accessories.
        if not re.search(r"\bcollector\s+booster\b", context):
            return False
        if not re.search(r"\b(?:display|booster box|booster pack|pack|box)\b", context):
            return False
        if re.search(r"\b(?:sleeve|playmat|deck box|binder|accessor|trove|prerelease)\b", _text(title)):
            return False
        return True
    if franchise == "ONE_PIECE":
        if not re.search(r"\b(?:peb[- ]?01|premium extra booster)\b", context):
            return False
        if not _english(f"{title} {url} {page_text}"):
            return False
        return bool(_one_piece_type(context))
    return False

def rejection_reason(product):
    if not isinstance(product, dict):
        return "invalid product"
    title, url = str(product.get("title") or ""), str(product.get("url") or "")
    page_text = str(product.get("page_text") or "")
    franchise = _franchise(title, url, page_text)
    if franchise == "POKEMON":
        return pokemon.rejection_reason(product)
    if candidate_allowed(title, url, page_text):
        return ""
    if franchise == "LORCANA":
        return "not an English Into the Inkdark sealed product"
    if franchise == "ONE_PIECE":
        return "not an English PEB-01 sealed booster product"
    return "unsupported TCG franchise or product"

def canonical_identity(product):
    title, url = str(product.get("title") or ""), str(product.get("url") or "")
    franchise = _franchise(title, url, str(product.get("page_text") or ""))
    if franchise == "POKEMON":
        return pokemon.canonical_identity(title, url)
    if franchise == "LORCANA":
        context = _text(f"{title} {url}")
        if "collector booster" in context and re.search(r"\b(?:display|box)\b", context):
            product_type, suffix = "COLLECTOR_BOOSTER_DISPLAY", "collector-display"
            label = "Collector Booster Display"
        elif re.search(r"\b(?:display|booster box)\b", context):
            product_type, suffix = "BOOSTER_DISPLAY", "booster-display"
            label = "Booster Display"
        elif "trove" in context:
            product_type, suffix = "ILLUMINEERS_TROVE", "trove"
            label = "Illumineer's Trove"
        elif "prerelease" in context:
            product_type, suffix = "PRERELEASE_BOX", "prerelease"
            label = "Prerelease Box"
        else:
            product_type, suffix = "BOOSTER_PACK", "booster-pack"
            label = "Booster Pack"
        return {
            "canonical_id": f"lorcana-into-the-inkdark-{suffix}",
            "canonical_title": f"Disney Lorcana – Into the Inkdark {label} (English)",
            "franchise": "LORCANA", "set_id": "INTO-THE-INKDARK",
            "set_name": "Into the Inkdark", "language": "EN",
            "product_type": product_type, "official_product": True, "sealed": True,
            "catalog_version": CATALOG_VERSION,
        }
    context = _text(f"{title} {url}")
    kind = _one_piece_type(context)
    labels = {"CASE": "Case", "DISPLAY": "Booster Display (12 Packs)", "BOOSTER_PACK": "Booster Pack"}
    suffix = {"CASE": "case", "DISPLAY": "display", "BOOSTER_PACK": "booster-pack"}[kind]
    return {
        "canonical_id": f"one-piece-peb-01-{suffix}",
        "canonical_title": f"One Piece Card Game – PEB-01 Premium Extra Booster {labels[kind]}",
        "franchise": "ONE_PIECE", "set_id": "PEB-01",
        "set_name": "Premium Extra Booster", "language": "EN",
        "product_type": kind, "official_product": True, "sealed": True,
        "catalog_version": CATALOG_VERSION,
    }

def enrich_product(product):
    if not candidate_allowed(product.get("title", ""), product.get("url", ""), product.get("page_text", "")):
        return None
    enriched = dict(product)
    identity = canonical_identity(enriched)
    enriched.update(identity)
    if identity.get("franchise") == "ONE_PIECE":
        kind = identity["product_type"]
        enriched["packaging"] = {"CASE": "CASE", "DISPLAY": "DISPLAY", "BOOSTER_PACK": "SINGLE"}[kind]
        if kind == "DISPLAY":
            enriched["pack_quantity"] = 12
    elif identity.get("franchise") == "LORCANA":
        kind = identity["product_type"]
        if kind in {"BOOSTER_DISPLAY", "COLLECTOR_BOOSTER_DISPLAY"}:
            enriched["packaging"] = "DISPLAY"
            enriched["pack_quantity"] = 24 if kind == "BOOSTER_DISPLAY" else 12
        elif kind == "BOOSTER_PACK":
            enriched["packaging"] = "SINGLE"
            enriched["pack_quantity"] = 1
        else:
            enriched["packaging"] = "BOX"
            enriched["pack_quantity"] = 1
    else:
        enriched.setdefault("packaging", "DISPLAY")
    return enriched

def build_catalog(products):
    grouped = {}
    for url, product in products.items():
        if isinstance(product, dict) and product.get("official_product"):
            grouped.setdefault(product["canonical_id"], []).append((url, product))
    catalog = {}
    for canonical_id, pairs in sorted(grouped.items()):
        exemplar = pairs[0][1]
        listings = []
        states = Counter()
        shops = set()
        for url, product in pairs:
            state = product.get("state", "UNKNOWN")
            states[state] += 1
            shops.add(product.get("shop_id") or product.get("shop") or "")
            listings.append({
                "shop_id": product.get("shop_id", ""), "shop": product.get("shop", ""),
                "title": product.get("title", ""), "url": product.get("url") or url,
                "state": state, "price": product.get("price", ""),
                "currency": product.get("currency", ""), "stale": bool(product.get("stale")),
                "last_checked": product.get("last_checked"), "available": bool(product.get("available")),
                "packaging": product.get("packaging", "SINGLE"),
                "pack_quantity": product.get("pack_quantity", 1),
            })
        catalog[canonical_id] = {
            "canonical_id": canonical_id, "canonical_title": exemplar.get("canonical_title", ""),
            "franchise": exemplar.get("franchise", ""), "set_id": exemplar.get("set_id", ""),
            "set_name": exemplar.get("set_name", ""), "language": exemplar.get("language", ""),
            "product_type": exemplar.get("product_type", ""), "official_product": True,
            "sealed": True, "listing_count": len(listings),
            "shop_count": len({shop for shop in shops if shop}),
            "aggregate_state": min((item["state"] for item in listings),
                                   key=lambda state: pokemon.STATE_PRIORITY.get(state, 99)),
            "state_counts": dict(sorted(states.items())), "listings": listings,
        }
    return catalog

def enrich_status(status):
    status = deepcopy(status) if isinstance(status, dict) else {}
    source = status.get("products", {}) if isinstance(status.get("products"), dict) else {}
    products, rejected = {}, []
    for url, product in source.items():
        if not isinstance(product, dict):
            continue
        reason = rejection_reason(product)
        if reason:
            rejected.append({"url": url, "shop_id": product.get("shop_id", ""),
                             "title": product.get("title", ""), "reason": reason})
            continue
        enriched = enrich_product(product)
        if enriched:
            products[url] = enriched
    shops = status.get("shops", {}) if isinstance(status.get("shops"), dict) else {}
    counts = Counter(item.get("shop_id") for item in products.values() if item.get("shop_id"))
    for shop_id, shop in shops.items():
        if isinstance(shop, dict):
            shop["product_count"] = counts.get(shop_id, 0)
    status["products"] = products
    status["shops"] = shops
    status["catalog"] = build_catalog(products)
    franchises = Counter(item.get("franchise", "") for item in products.values())
    status["catalog_meta"] = {
        "version": CATALOG_VERSION, "official_whitelist": True,
        "listings": len(products), "canonical_products": len(status["catalog"]),
        "franchise_counts": dict(sorted(franchises.items())),
        "rejected_products": len(rejected),
    }
    status["version"] = max(int(status.get("version", 0) or 0), 8)
    return status, rejected
