import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7",
    "Upgrade-Insecure-Requests": "1",
}
TIMEOUT = (5, 15)

TESTS = [
    ("playingcards.de", "https://www.playingcards.de/", "https://www.playingcards.de/pokemon.html"),
    ("duo-shop", "https://www.duo-shop.de/", "https://www.duo-shop.de/produkte/spielzeug/sammelkarten/"),
    ("Netto Online", "https://www.netto-online.de/", "https://www.netto-online.de/pokemon-tcg-30th-anniversary-celebration-elite-trainer-box-englisch/p-3203254000"),
    ("Kaufland", "https://www.kaufland.de/", "https://www.kaufland.de/product/573179383/"),
    ("Galaxus", "https://www.galaxus.de/", "https://www.galaxus.de/de/s5/product/pokemon-30th-anniversary-elite-trainer-box-en-englisch-box-set-collection-sammelkarten-72348007"),
    ("GALERIA", "https://www.galeria.de/", "https://www.galeria.de/kinder/spielzeug/spiele-und-puzzles/gesellschaftsspiele-und-co/pokemon-karten"),
]

for name, home, target in TESTS:
    session = requests.Session()
    session.headers.update(HEADERS)
    try:
        home_response = session.get(home, timeout=TIMEOUT, allow_redirects=True)
        home_result = f"{home_response.status_code} {home_response.url}"
    except Exception as exc:
        home_result = f"ERROR {type(exc).__name__}: {exc}"

    cookie_count = len(session.cookies)
    try:
        target_response = session.get(
            target,
            headers={"Referer": home},
            timeout=TIMEOUT,
            allow_redirects=True,
        )
        target_result = f"{target_response.status_code} {target_response.url} bytes={len(target_response.content)}"
    except Exception as exc:
        target_result = f"ERROR {type(exc).__name__}: {exc}"

    print(f"SESSION_PROBE | {name} | home={home_result} | cookies={cookie_count} | target={target_result}", flush=True)
