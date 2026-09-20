import re
import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml,text/plain,*/*",
    "Accept-Language": "de-DE,de;q=0.9,en;q=0.7",
}

DIRECT = [
    "https://www.mueller.de/robots.txt",
    "https://www.mueller.de/sitemaps/sitemap.xml",
    "https://www.mueller.de/b/pokemon/",
    "https://www.mueller.de/c/spielwaren/spiele-puzzles/sammelkarten/",
    "https://www.mueller.de/p/pokemon-sammelkartenspiel-pikachu-deck-box-PPN3084075/",
]
READER = [
    "https://r.jina.ai/http://www.mueller.de/c/spielwaren/spiele-puzzles/sammelkarten/",
    "https://r.jina.ai/http://www.mueller.de/b/pokemon/",
    "https://r.jina.ai/http://www.mueller.de/p/pokemon-sammelkartenspiel-pikachu-deck-box-PPN3084075/",
]

s = requests.Session()
s.headers.update(HEADERS)

for url in DIRECT + READER:
    try:
        r = s.get(url, timeout=(5, 20), allow_redirects=True)
        print(f"{r.status_code} {len(r.content):>8} {r.headers.get('content-type','')} {r.url}")
        text = r.text
        if r.ok:
            markers = [x for x in ("Pokemon", "POKÉMON", "Lieferbar", "nicht lieferbar", "30th", "30 Jahre") if x.lower() in text.lower()]
            print("MARKERS", markers)
            links = re.findall(r"\[([^\]]{0,160})\]\((https?://[^)\s]+|/[^)\s]+)\)", text)
            for label, href in links[:20]:
                if "pokemon" in (label + " " + href).lower() or "30" in (label + " " + href).lower():
                    print("LINK", label[:100], href)
    except Exception as exc:
        print("ERR", url, repr(exc))
