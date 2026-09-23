import ast
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin

import requests

HISTORICAL_RETIRED = {
    "cardgameworld", "catchyourcards", "cherrytcg", "duoshop", "evocards",
    "fantasywelt", "farmersshop", "galaxus", "hawaiicards", "kaufland",
    "keepseven", "lootcave", "mueller", "nettoonline", "pocketgames",
    "pokeelite", "pokegeodude", "pokestorm", "spielwarenkroemer", "tcgdistro",
    "traderonline", "vedes",
}

# Some entries were removed from the consolidated retailer catalog before this
# Railway migration. Keep their last known monitor configuration here only for
# this one-time reachability audit so every historical shop gets retested.
HISTORICAL_DEFS = {
    "cardgameworld": {
        "id": "cardgameworld", "name": "CardGameWorld", "base": "https://cardgameworld.be",
        "discovery": "/en/", "prospect_discoveries": [
            {"path": "/en/"}, {"path": "/en/search?controller=search&s=30th+Celebration"},
        ],
    },
    "catchyourcards": {
        "id": "catchyourcards", "name": "CatchYourCards", "base": "https://catchyourcards.nl",
        "discovery": "/categorie/pokemon/30th-celebration/", "prospect_discoveries": [
            {"path": "/categorie/pokemon/30th-celebration/"}, {"path": "/30th-celebration/"},
        ],
    },
    "farmersshop": {
        "id": "farmersshop", "name": "Farmers Shop", "base": "https://farmers-shop.de",
        "discovery": "/SAMMELKARTEN-STICKER", "prospect_discoveries": [
            {"path": "/SAMMELKARTEN-STICKER"}, {"path": "/?qs=30th"},
        ],
    },
    "mueller": {
        "id": "mueller", "name": "MÜLLER", "base": "https://www.mueller.de",
        "discovery": "/c/spielwaren/spiele-puzzles/sammelkarten/", "prospect_discoveries": [
            {"path": "/c/spielwaren/spiele-puzzles/sammelkarten/"},
            {"path": "/c/spielwaren/spiele-puzzles/spiele/sammelkarten/pokemon/"},
        ],
    },
    "pocketgames": {
        "id": "pocketgames", "name": "PocketGames", "base": "https://pocketgames.nl",
        "discovery": "/collections/pre-orders", "prospect_discoveries": [
            {"path": "/collections/pre-orders"}, {"path": "/collections/all"},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    "pokeelite": {
        "id": "pokeelite", "name": "PokéElite TCG", "base": "https://pokeelitetcg.com",
        "discovery": "/en/collections/30-aniversario", "prospect_discoveries": [
            {"path": "/en/collections/30-aniversario"}, {"path": "/en/search?q=30th&type=product"},
        ],
    },
    "tcgdistro": {
        "id": "tcgdistro", "name": "TCGDistro", "base": "https://thetcgdistro.com",
        "discovery": "/de/collections/pokemon-etb", "prospect_discoveries": [
            {"path": "/de/collections/pokemon-etb"}, {"path": "/de/collections/pokemon-pre-order"},
            {"path": "/de/collections/all?page=2"},
        ],
    },
    "traderonline": {
        "id": "traderonline", "name": "Trader-Online", "base": "https://trader-online.de",
        "discovery": "/en/world-of-pokemon/", "prospect_discoveries": [
            {"path": "/en/world-of-pokemon/"}, {"path": "/en/search?sSearch=30th"},
        ],
    },
    "vedes": {
        "id": "vedes", "name": "VEDES", "base": "https://www.vedes.com",
        "discovery": "/m/pokemon-sammelkarten", "prospect_discoveries": [
            {"path": "/m/pokemon-sammelkarten"},
        ],
    },
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,de;q=0.7",
}
TARGET_MARKERS = ("30th celebration", "30th anniversary", "elite trainer box", "ultra-premium", "ultra premium")


def first_literal_assignment(name):
    tree = ast.parse(Path("retailer_catalog.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            try:
                return ast.literal_eval(node.value)
            except Exception:
                continue
    return None


def fetch(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=(4, 8), allow_redirects=True)
        body = r.text[:250000] if r.text else ""
        lower = body.lower()
        challenge = any(x in lower for x in ("just a moment", "cf-chl-", "attention required", "access denied"))
        return {
            "url": url, "status": r.status_code, "final": r.url,
            "bytes": len(r.content or b""),
            "target_marker": any(x in lower for x in TARGET_MARKERS),
            "challenge": challenge,
        }
    except Exception as exc:
        return {"url": url, "error": f"{type(exc).__name__}: {exc}"}


def audit(shop, seeds):
    urls = []
    base = shop.get("base", "").rstrip("/")
    if base:
        urls.append(urljoin(base + "/", str(shop.get("discovery") or "/").lstrip("/")))
        for item in shop.get("prospect_discoveries") or []:
            path = item.get("path") if isinstance(item, dict) else item
            if path:
                urls.append(urljoin(base + "/", str(path).lstrip("/")))
    urls.extend(seeds[:2])
    unique = []
    for url in urls:
        if url and url not in unique:
            unique.append(url)
    checks = [fetch(u) for u in unique[:4]]
    good = [c for c in checks if c.get("status") == 200 and not c.get("challenge")]
    target_good = [c for c in good if c.get("target_marker")]
    blocked = [c for c in checks if c.get("status") in (401, 403, 423, 429) or c.get("challenge")]
    verdict = "REACTIVATE" if target_good else ("RETRYABLE" if good else "KEEP_RETIRED")
    return {
        "id": shop.get("id"), "name": shop.get("name"), "base": base,
        "verdict": verdict, "checks": checks, "good": len(good),
        "target_good": len(target_good), "blocked": len(blocked)
    }


def main():
    all_prospects = first_literal_assignment("ALL_PROSPECTS") or []
    direct_seeds = first_literal_assignment("DIRECT_SEEDS") or {}
    by_id = {s.get("id"): s for s in all_prospects if isinstance(s, dict) and s.get("id")}
    for shop_id, spec in HISTORICAL_DEFS.items():
        by_id.setdefault(shop_id, spec)
    missing = sorted(HISTORICAL_RETIRED - set(by_id))
    print("RETIRED_COUNT", len(HISTORICAL_RETIRED), "DEFINITIONS", len(HISTORICAL_RETIRED & set(by_id)), "MISSING", missing, flush=True)
    results = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(audit, by_id[sid], direct_seeds.get(sid, [])): sid for sid in sorted(HISTORICAL_RETIRED) if sid in by_id}
        for fut in as_completed(futs):
            result = fut.result()
            results.append(result)
            print("AUDIT", json.dumps(result, ensure_ascii=False, separators=(",", ":")), flush=True)
    summary = {k: sorted(r["id"] for r in results if r["verdict"] == k) for k in ("REACTIVATE", "RETRYABLE", "KEEP_RETIRED")}
    print("SUMMARY", json.dumps(summary, ensure_ascii=False, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
