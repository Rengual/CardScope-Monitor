import json, os, re, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

import product_catalog
from retailer_catalog import CORE_SHOPS, ALL_PROSPECTS

STATUS_FILE = Path("status.json")
HEALTH_FILE = Path("monitor_health.json")
HEADERS = {"User-Agent":"Mozilla/5.0 (compatible; Pokemon30Monitor/1.0)","Accept-Language":"en,de;q=0.8"}
TIMEOUT=(5,12)
SHOP_WORKERS=max(1,int(os.environ.get("SHOP_WORKERS","4")))
PRODUCT_WORKERS=max(1,int(os.environ.get("PRODUCT_WORKERS","2")))
NTFY_TOPIC=os.environ.get("NTFY_TOPIC","").strip()

# One registry, one direct URL per shop, no proxies, relays, reader services,
# platform APIs, sitemaps, retries, special-case fallbacks or blocked workers.
_seen=set()
SHOPS=[]
for raw in [*CORE_SHOPS,*ALL_PROSPECTS]:
    if raw.get("id") in _seen: continue
    _seen.add(raw["id"])
    SHOPS.append({"id":raw["id"],"name":raw["name"],"base":raw["base"],"discovery":raw["discovery"]})

def get(url):
    r=requests.get(url,headers=HEADERS,timeout=TIMEOUT)
    r.raise_for_status()
    return r

def text(soup):
    return re.sub(r"\s+"," ",soup.get_text(" ",strip=True))

def state_from(s):
    t=s.lower()
    if any(x in t for x in ("sold out","out of stock","ausverkauft","nicht vorrätig","niet op voorraad","unavailable")): return "OUT_OF_STOCK"
    if any(x in t for x in ("pre-order","preorder","pre order","vorbestell")): return "PREORDER"
    if any(x in t for x in ("coming soon","demnächst","bald verfügbar","not yet available")): return "COMING_SOON"
    if any(x in t for x in ("add to cart","in den warenkorb","auf lager","in stock","op voorraad")): return "IN_STOCK"
    return "UNKNOWN"

def title_of(soup, fallback):
    for sel in ("h1","meta[property='og:title']","title"):
        n=soup.select_one(sel)
        if n:
            v=n.get("content") if n.name=="meta" else n.get_text(" ",strip=True)
            if v: return re.sub(r"\s+"," ",v).strip()
    return fallback

def price_of(soup):
    m=re.search(r"(?:€|EUR)\s*([0-9]{1,5}(?:[.,][0-9]{2})?)|([0-9]{1,5}(?:[.,][0-9]{2})?)\s*(?:€|EUR)",text(soup),re.I)
    return (m.group(1) or m.group(2)) if m else ""

def inspect(shop,url,hint):
    r=get(url)
    soup=BeautifulSoup(r.text,"html.parser")
    title=title_of(soup,hint)
    page=text(soup)
    if not product_catalog.candidate_allowed(title,url=url,page_text=page): return None
    p={"shop":shop["name"],"shop_id":shop["id"],"title":title,"url":url,"state":state_from(page),"price":price_of(soup)}
    p["available"]=p["state"]=="IN_STOCK"
    return product_catalog.enrich_product(p)

def discover(shop):
    url=urljoin(shop["base"],shop["discovery"])
    r=get(url)
    soup=BeautifulSoup(r.text,"html.parser")
    links={}
    host=urlparse(shop["base"]).netloc.removeprefix("www.")
    for a in soup.find_all("a",href=True):
        href=urljoin(url,a["href"]).split("#",1)[0]
        if urlparse(href).netloc.removeprefix("www.")!=host: continue
        label=re.sub(r"\s+"," ",a.get_text(" ",strip=True)).strip()
        if product_catalog.candidate_allowed(label,url=href):
            links[href]=label
    return links

def run_shop(shop,old_products):
    started=time.monotonic()
    try:
        links=discover(shop)
        products={}
        with ThreadPoolExecutor(max_workers=PRODUCT_WORKERS) as ex:
            fs={ex.submit(inspect,shop,u,t):u for u,t in links.items()}
            for f in as_completed(fs):
                try:
                    p=f.result()
                    if p: products[p["url"]]=p
                except Exception:
                    pass
        return shop["id"],{"ok":True,"name":shop["name"],"last_error":"","checked_at":int(time.time())},products,int((time.monotonic()-started)*1000)
    except Exception as e:
        # A failed shop keeps its last known products. Failure is visible, data is not destroyed.
        kept={u:p for u,p in old_products.items() if p.get("shop_id")==shop["id"]}
        return shop["id"],{"ok":False,"name":shop["name"],"last_error":str(e),"checked_at":int(time.time())},kept,int((time.monotonic()-started)*1000)

def notify(old,new):
    if not NTFY_TOPIC: return 0
    sent=0
    for u,p in new.items():
        before=old.get(u,{})
        if p.get("state") in {"IN_STOCK","PREORDER"} and before.get("state")!=p.get("state"):
            try:
                requests.post("https://ntfy.sh/"+NTFY_TOPIC,data=(p["title"]+"\n"+p["shop"]+"\n"+p["url"]).encode(),headers={"Title":"Pokemon 30th","Priority":"urgent"},timeout=10).raise_for_status()
                sent+=1
            except Exception as e: print("NTFY:",e,flush=True)
    return sent

def main():
    try: old=json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except Exception: old={"products":{},"shops":{}}
    old_products=old.get("products",{})
    shops={}; products={}; timings={}
    with ThreadPoolExecutor(max_workers=SHOP_WORKERS) as ex:
        fs={ex.submit(run_shop,s,old_products):s for s in SHOPS}
        for f in as_completed(fs):
            sid,st,ps,ms=f.result(); shops[sid]=st; products.update(ps); timings[sid]=ms
            print(f"[{st['name']}] {'OK' if st['ok'] else 'FEHLER'} | {len(ps)} Produkte | {ms} ms"+(f" | {st['last_error']}" if not st["ok"] else ""),flush=True)
    status={"products":products,"shops":shops}
    STATUS_FILE.write_text(json.dumps(status,ensure_ascii=False,indent=2,sort_keys=True),encoding="utf-8")
    ok=sum(1 for x in shops.values() if x["ok"]); failed=len(shops)-ok
    health={"health":"OK" if not failed else "DEGRADED","mode":"slim","total_shops":len(shops),"successful_shops":ok,"failed_shops":failed,"products":len(products),"failed":[{"id":k,"name":v["name"],"error":v["last_error"]} for k,v in shops.items() if not v["ok"]],"shop_timings_ms":timings}
    HEALTH_FILE.write_text(json.dumps(health,ensure_ascii=False,indent=2),encoding="utf-8")
    sent=notify(old_products,products)
    print(f"SLIM fertig: {ok}/{len(shops)} Shops OK | {len(products)} Listings | {sent} ntfy",flush=True)

if __name__=="__main__": main()
