import re
import requests

HEADERS={
  "User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36",
  "Accept":"text/html,application/xml,text/xml,*/*;q=0.8",
  "Accept-Language":"de-DE,de;q=0.9,en;q=0.8",
}
TIMEOUT=(5,15)
TESTS=[
 ("playingcards sitemap","https://www.playingcards.de/sitemap.xml"),
 ("playingcards robots","https://www.playingcards.de/robots.txt"),
 ("playingcards sitemap-index","https://www.playingcards.de/sitemap_index.xml"),
 ("duo sitemap","https://www.duo-shop.de/sitemap.xml"),
 ("duo robots","https://www.duo-shop.de/robots.txt"),
 ("duo pokemon","https://www.duo-shop.de/l/pokemon/"),
 ("netto sitemap","https://www.netto-online.de/sitemap.xml"),
 ("netto robots","https://www.netto-online.de/robots.txt"),
 ("netto category","https://www.netto-online.de/sammelkarten/c-N06081404"),
 ("kaufland sitemap","https://www.kaufland.de/sitemap.xml"),
 ("kaufland robots","https://www.kaufland.de/robots.txt"),
 ("galaxus products sitemap","https://www.galaxus.de/sitemap/v2/products-sitemap.xml"),
 ("galaxus robots","https://www.galaxus.de/robots.txt"),
 ("galeria sitemap","https://www.galeria.de/sitemap.xml"),
 ("galeria robots","https://www.galeria.de/robots.txt"),
]
needles=("30th","573179383","72348007","pokemon","elite-trainer","elite trainer","ultra-premium","ultra premium")
for name,url in TESTS:
    try:
        r=requests.get(url,headers=HEADERS,timeout=TIMEOUT,allow_redirects=True)
        text=r.text or ""
        hits=[n for n in needles if n in text.lower()]
        locs=re.findall(r"<loc>(.*?)</loc>",text,re.I|re.S)
        interesting=[x.strip() for x in locs if any(n in x.lower() for n in needles)][:8]
        print(f"STRUCT_PROBE | {name} | {r.status_code} | {r.headers.get('content-type','')} | bytes={len(r.content)} | final={r.url} | hits={hits} | locs={len(locs)}",flush=True)
        for x in interesting:
            print(f"STRUCT_LOC | {name} | {x}",flush=True)
    except Exception as e:
        print(f"STRUCT_PROBE | {name} | ERROR {type(e).__name__}: {e}",flush=True)
