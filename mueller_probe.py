import re
import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml,text/plain,*/*",
    "Accept-Language": "de-DE,de;q=0.9,en;q=0.7",
}

URLS = [
    "https://www.mueller.de/robots.txt",
    "https://www.mueller.de/sitemaps/sitemap.xml",
    "https://www.mueller.de/b/pokemon/",
    "https://www.mueller.de/c/spielwaren/spiele-puzzles/sammelkarten/",
    "https://www.mueller.de/c/spielwaren/spiele-puzzles/spiele/sammelkarten/pokemon/",
    "https://www.mueller.de/p/pokemon-sammelkartenspiel-pikachu-deck-box-PPN3084075/",
]

s = requests.Session()
s.headers.update(HEADERS)

for url in URLS:
    try:
        r = s.get(url, timeout=(5, 15), allow_redirects=True)
        print(f"{r.status_code} {len(r.content):>8} {r.headers.get('content-type','')} {r.url}")
        if "sitemap" in url and r.ok:
            locs = re.findall(r"<loc[^>]*>\s*(.*?)\s*</loc>", r.text, re.I | re.S)
            print(f"SITEMAP_LOCS={len(locs)}")
            for loc in locs[:80]:
                print("LOC", loc.strip())
    except Exception as exc:
        print("ERR", url, repr(exc))
