from pathlib import Path


def repl(path, old, new, label):
    p=Path(path); s=p.read_text(encoding='utf-8')
    if old not in s:
        raise SystemExit(f'{label}: block not found in {path}')
    p.write_text(s.replace(old,new,1),encoding='utf-8')

# ------------------------------------------------------------------
# 1. GitHub Actions OIDC + private Railway relay URL.
# ------------------------------------------------------------------
repl('.github/workflows/cardsrfun.yml',
'''    permissions:
      contents: write
''',
'''    permissions:
      contents: write
      id-token: write
''','workflow oidc permission')
repl('.github/workflows/cardsrfun.yml',
'''        env:
          NTFY_TOPIC: ${{ secrets.NTFY_TOPIC }}
        run: python -u run_monitor_v5.py
''',
'''        env:
          NTFY_TOPIC: ${{ secrets.NTFY_TOPIC }}
          RETAIL_RELAY_URL: https://private-control-center-production.up.railway.app/api/retailer-fetch
        run: python -u run_monitor_v5.py
''','workflow relay env')

# ------------------------------------------------------------------
# 2. Monitor: OIDC-authenticated relay fallback for allowlisted hosts.
# ------------------------------------------------------------------
p=Path('monitor.py'); s=p.read_text(encoding='utf-8')
anchor='''HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/140.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/json",
    "Accept-Language": "en-US,en;q=0.9,de;q=0.7",
}
'''
insert=anchor+'''
RETAIL_RELAY_HOSTS = {"tcg-love.de", "www.tcg-love.de"}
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
'''
if anchor not in s: raise SystemExit('monitor headers anchor not found')
s=s.replace(anchor,insert,1)
old='''    if reader_fallback:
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

    raise last_error
'''
new='''    if reader_fallback:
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
'''
if old not in s: raise SystemExit('monitor fetch block not found')
s=s.replace(old,new,1); p.write_text(s,encoding='utf-8')

# ------------------------------------------------------------------
# 3. Private relay endpoint, OIDC protected and host allowlisted.
# ------------------------------------------------------------------
p=Path('private_dashboard/app.py'); s=p.read_text(encoding='utf-8')
s=s.replace('from pathlib import Path\n\nimport jwt\n', 'from pathlib import Path\nfrom urllib.parse import urljoin, urlparse\n\nimport jwt\nimport requests\n',1)
anchor='''JWKS = PyJWKClient("https://token.actions.githubusercontent.com/.well-known/jwks")
'''
insert=anchor+'''
RETAIL_RELAY_HOSTS = {"tcg-love.de", "www.tcg-love.de"}
RETAIL_RELAY_MAX_BYTES = 2_000_000
RETAIL_RELAY_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,de;q=0.7",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Upgrade-Insecure-Requests": "1",
}
'''
if anchor not in s: raise SystemExit('app JWKS anchor not found')
s=s.replace(anchor,insert,1)
route_anchor='''@app.post("/api/update")
def update_snapshot():
'''
route='''def _oidc_claims_from_request():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise PermissionError("missing bearer token")
    return _verify_github_oidc(header.split(" ", 1)[1].strip())


def _valid_relay_url(url):
    parsed = urlparse(str(url or ""))
    return parsed.scheme == "https" and parsed.hostname in RETAIL_RELAY_HOSTS


@app.post("/api/retailer-fetch")
def retailer_fetch():
    try:
        claims = _oidc_claims_from_request()
    except PermissionError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 401
    except Exception as exc:
        return jsonify({"ok": False, "error": f"invalid GitHub OIDC token: {exc}"}), 403

    payload = request.get_json(silent=True) or {}
    target = str(payload.get("url") or "").strip()
    if not _valid_relay_url(target):
        return jsonify({"ok": False, "error": "retailer URL not allowed"}), 400

    session_http = requests.Session()
    session_http.headers.update(RETAIL_RELAY_HEADERS)
    current = target
    try:
        for _ in range(5):
            upstream = session_http.get(current, timeout=(5, 15), allow_redirects=False)
            if 300 <= upstream.status_code < 400 and upstream.headers.get("Location"):
                next_url = urljoin(current, upstream.headers["Location"])
                if not _valid_relay_url(next_url):
                    return jsonify({"ok": False, "error": "redirect target not allowed"}), 502
                current = next_url
                continue
            if upstream.status_code >= 400:
                return jsonify({"ok": False, "error": "upstream blocked", "status": upstream.status_code}), 502
            body = upstream.content
            if not body:
                return jsonify({"ok": False, "error": "empty upstream response"}), 502
            if len(body) > RETAIL_RELAY_MAX_BYTES:
                return jsonify({"ok": False, "error": "upstream response too large"}), 502
            response = Response(body, status=200, content_type=upstream.headers.get("Content-Type", "text/html"))
            response.headers["X-Relay-Upstream-Status"] = str(upstream.status_code)
            response.headers["X-Relay-Final-Host"] = urlparse(current).hostname or ""
            response.headers["X-Relay-Repository"] = claims.get("repository", "")
            return response
        return jsonify({"ok": False, "error": "too many upstream redirects"}), 502
    except requests.RequestException as exc:
        return jsonify({"ok": False, "error": f"upstream request failed: {exc}"}), 502


@app.post("/api/update")
def update_snapshot():
'''
if route_anchor not in s: raise SystemExit('app update route anchor not found')
s=s.replace(route_anchor,route,1); p.write_text(s,encoding='utf-8')

p=Path('private_dashboard/requirements.txt'); req=p.read_text(encoding='utf-8')
if 'requests==' not in req: req += 'requests==2.34.2\n'
p.write_text(req,encoding='utf-8')

# ------------------------------------------------------------------
# 4. Active / WATCH / retired separation.
# ------------------------------------------------------------------
p=Path('run_monitor_v5.py'); s=p.read_text(encoding='utf-8')
old='''RETIRED_SHOP_IDS = {"spielwarenkroemer"}
monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop.get("id") not in RETIRED_SHOP_IDS]
'''
new='''RETIRED_SHOP_IDS = {
    "spielwarenkroemer", "traderonline", "farmersshop", "vedes", "evocards",
    "hawaiicards", "duoshop", "keepseven", "fantasywelt",
}
WATCH_ONLY_SHOP_IDS = {
    "tcgdistro", "catchyourcards", "pocketgames", "cherrytcg",
    "nettoonline", "kaufland", "galaxus", "lootcave",
}
monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop.get("id") not in RETIRED_SHOP_IDS]
'''
if old not in s: raise SystemExit('v5 retired block not found')
s=s.replace(old,new,1)
old='''    if _shop.get("id") in {"tcgdistro", "pocketgames", "catchyourcards"}:
        _shop["reader_fallback"] = True
HEALTH_FILE = Path("monitor_health.json")
'''
new='''    if _shop.get("id") in {"tcgdistro", "pocketgames", "catchyourcards"}:
        _shop["reader_fallback"] = True
    if _shop.get("id") == "tcglove":
        _shop.update({
            "discovery": "/pokemon/pokemon-vorbestellung/",
            "listing_only": True,
            "allow_empty": True,
            "reader_fallback": True,
        })
HEALTH_FILE = Path("monitor_health.json")
'''
if old not in s: raise SystemExit('v5 shop overrides block not found')
s=s.replace(old,new,1)
# Add watch flag before return from process wrapper (use the last return result in wrapper region).
old='''        print(f"[{shop.get('name', shop_id)}] SHOP-FEHLER ({previous_failures}): {error}")

    return result


monitor.process_shop = _process_shop_with_health
'''
new='''        print(f"[{shop.get('name', shop_id)}] SHOP-FEHLER ({previous_failures}): {error}")

    if isinstance(result.get("status"), dict):
        if shop_id in WATCH_ONLY_SHOP_IDS and not result.get("successful"):
            result["status"]["watch_only"] = True
        else:
            result["status"].pop("watch_only", None)

    return result


monitor.process_shop = _process_shop_with_health
'''
if old not in s: raise SystemExit('v5 process return anchor not found')
s=s.replace(old,new,1)
# Health excludes watch-only entries and reports them separately.
old='''    successful = []
    failed = []
    for shop in selected:
        entry = shop_status.get(shop["id"], {})
        item = {
            "id": shop["id"],
            "name": shop["name"],
            "error": entry.get("last_error", "") if isinstance(entry, dict) else "",
        }
        if isinstance(entry, dict) and entry.get("ok") is True:
            successful.append(item)
        else:
            if not item["error"]:
                item["error"] = "kein erfolgreicher Status für diesen Lauf"
            failed.append(item)

    total = len(selected)
    ok_count = len(successful)
    ratio = (ok_count / total) if total else 0.0
'''
new='''    successful = []
    failed = []
    watch = []
    for shop in selected:
        entry = shop_status.get(shop["id"], {})
        item = {
            "id": shop["id"],
            "name": shop["name"],
            "error": entry.get("last_error", "") if isinstance(entry, dict) else "",
        }
        if isinstance(entry, dict) and entry.get("ok") is True:
            successful.append(item)
        elif isinstance(entry, dict) and entry.get("watch_only") is True:
            watch.append(item)
        else:
            if not item["error"]:
                item["error"] = "kein erfolgreicher Status für diesen Lauf"
            failed.append(item)

    total = len(successful) + len(failed)
    ok_count = len(successful)
    ratio = (ok_count / total) if total else 1.0
'''
if old not in s: raise SystemExit('v5 health classify block not found')
s=s.replace(old,new,1)
old='''        "failed_shops": len(failed),
        "success_ratio": round(ratio, 4),
'''
new='''        "failed_shops": len(failed),
        "watch_shops": len(watch),
        "tracked_shops": len(selected),
        "success_ratio": round(ratio, 4),
'''
if old not in s: raise SystemExit('v5 health payload block not found')
s=s.replace(old,new,1)
old='''        f"MONITOR-HEALTH: {health} | Modus={mode} | "
        f"Shops={ok_count}/{total} | Listings={payload['products']} | "
        f"Katalog={payload['catalog_products']}"
'''
new='''        f"MONITOR-HEALTH: {health} | Modus={mode} | "
        f"Aktiv={ok_count}/{total} | Watch={len(watch)} | Listings={payload['products']} | "
        f"Katalog={payload['catalog_products']}"
'''
if old not in s: raise SystemExit('v5 health print block not found')
s=s.replace(old,new,1); p.write_text(s,encoding='utf-8')

# Merge must never resurrect retired rows.
p=Path('merge_status.py'); s=p.read_text(encoding='utf-8')
old='RETIRED_SHOP_IDS = {"squarecard", "spielwarenkroemer"}'
new='RETIRED_SHOP_IDS = {"squarecard", "spielwarenkroemer", "traderonline", "farmersshop", "vedes", "evocards", "hawaiicards", "duoshop", "keepseven", "fantasywelt"}'
if old not in s: raise SystemExit('merge retired set not found')
s=s.replace(old,new,1); p.write_text(s,encoding='utf-8')

# ------------------------------------------------------------------
# 5. Private sync health also treats watch-only as neutral.
# ------------------------------------------------------------------
p=Path('.github/workflows/private-control-center-sync.yml'); s=p.read_text(encoding='utf-8')
s=s.replace('''          ok = 0
          failed = []
          latest = 0
''','''          ok = 0
          failed = []
          watch = []
          latest = 0
''',1)
old='''              if item.get('ok') is True:
                  ok += 1
              else:
                  failed.append({
                      'id': shop_id,
                      'name': item.get('name', shop_id),
                      'error': item.get('last_error', 'kein erfolgreicher Status'),
                  })

          total = len(shops)
          ratio = ok / total if total else 0.0
'''
new='''              if item.get('ok') is True:
                  ok += 1
              elif item.get('watch_only') is True:
                  watch.append({
                      'id': shop_id,
                      'name': item.get('name', shop_id),
                      'error': item.get('last_error', 'extern blockiert'),
                  })
              else:
                  failed.append({
                      'id': shop_id,
                      'name': item.get('name', shop_id),
                      'error': item.get('last_error', 'kein erfolgreicher Status'),
                  })

          total = ok + len(failed)
          ratio = ok / total if total else 1.0
'''
if old not in s: raise SystemExit('sync health loop not found')
s=s.replace(old,new,1)
s=s.replace("              'failed_shops': len(failed),\n", "              'failed_shops': len(failed),\n              'watch_shops': len(watch),\n              'tracked_shops': len(shops),\n",1)
s=s.replace("              'failed': failed,\n", "              'failed': failed,\n              'watch': watch,\n",1)
s=s.replace("              f'Private snapshot: {ok}/{total} Shops, '\n", "              f'Private snapshot: {ok}/{total} aktive Shops, {len(watch)} Watch, '\n",1)
p.write_text(s,encoding='utf-8')

# ------------------------------------------------------------------
# 6. Flask-derived health + dashboard: WATCH is neutral, not red.
# ------------------------------------------------------------------
p=Path('private_dashboard/app.py'); s=p.read_text(encoding='utf-8')
s=s.replace('''    failed = []
    ok = 0
    latest = 0
''','''    failed = []
    watch = []
    ok = 0
    latest = 0
''',1)
old='''        if item.get("ok") is True:
            ok += 1
        else:
            failed.append({
                "id": shop_id,
                "name": item.get("name", shop_id),
                "error": item.get("last_error", "kein erfolgreicher Status"),
            })
    total = len(shops)
    ratio = ok / total if total else 0.0
'''
new='''        if item.get("ok") is True:
            ok += 1
        elif item.get("watch_only") is True:
            watch.append({
                "id": shop_id,
                "name": item.get("name", shop_id),
                "error": item.get("last_error", "extern blockiert"),
            })
        else:
            failed.append({
                "id": shop_id,
                "name": item.get("name", shop_id),
                "error": item.get("last_error", "kein erfolgreicher Status"),
            })
    total = ok + len(failed)
    ratio = ok / total if total else 1.0
'''
if old not in s: raise SystemExit('app derive health loop not found')
s=s.replace(old,new,1)
s=s.replace('''        "failed_shops": len(failed),
        "success_ratio": round(ratio, 4),
''','''        "failed_shops": len(failed),
        "watch_shops": len(watch),
        "tracked_shops": len(shops),
        "success_ratio": round(ratio, 4),
''',1)
s=s.replace('''        "failed": failed,
        "latest_shop_timestamp": latest,
''','''        "failed": failed,
        "watch": watch,
        "latest_shop_timestamp": latest,
''',1)
p.write_text(s,encoding='utf-8')

p=Path('dashboard/index.html'); s=p.read_text(encoding='utf-8')
s=s.replace('.shopok{color:var(--green);font-weight:800}.shopbad{color:var(--red);font-weight:800}', '.shopok{color:var(--green);font-weight:800}.shopbad{color:var(--red);font-weight:800}.shopwatch{color:var(--yellow);font-weight:800}',1)
s=s.replace('<option value="bad">Nur Probleme</option>', '<option value="bad">Nur Probleme</option><option value="watch">Nur Watch</option>',1)
s=s.replace('''function problemShops(){return shops.filter(s=>s.ok!==true).sort((a,b)=>(b.failures||0)-(a.failures||0)||String(a.name).localeCompare(String(b.name),'de'))}
''','''function problemShops(){return shops.filter(s=>s.ok!==true&&s.watch_only!==true).sort((a,b)=>(b.failures||0)-(a.failures||0)||String(a.name).localeCompare(String(b.name),'de'))}
function watchShops(){return shops.filter(s=>s.watch_only===true).sort((a,b)=>String(a.name).localeCompare(String(b.name),'de'))}
''',1)
old='''  const h=healthData||deriveHealth(),ok=shops.filter(s=>s.ok===true).length,bad=shops.length-ok;
'''
new='''  const h=healthData||deriveHealth(),ok=shops.filter(s=>s.ok===true).length,bad=problemShops().length,watch=watchShops().length;
'''
if old not in s: raise SystemExit('dashboard summary counts not found')
s=s.replace(old,new,1)
s=s.replace("  $('#shopCoverage').textContent=shops.length?`${Math.round(ok/shops.length*100)} % gesund`:'—';\n", "  const active=ok+bad;$('#shopCoverage').textContent=active?`${Math.round(ok/active*100)} % aktiv gesund · ${watch} Watch`:`${watch} Watch`;\n",1)
old='''function shopRow(s){return`<tr><td><b>${esc(s.name||s.id)}</b><div class="tiny">${esc(s.id)}</div></td><td class="${s.ok===true?'shopok':'shopbad'}">${s.ok===true?'● OK':'● PROBLEM'}</td><td>${Number(s.product_count)||0}</td><td>${Number(s.failures)||0}</td><td>${fmtTime(s.last_success)}</td><td>${fmtTime(s.last_failure)}</td><td><div class="error" style="max-width:440px" title="${esc(s.last_error||'')}">${esc(s.last_error||'—')}</div></td></tr>`}
function filteredShops(){const q=$('#shopSearch').value.trim().toLowerCase(),hf=$('#shopHealthFilter').value,sort=$('#shopSort').value;let a=shops.filter(s=>(!q||`${s.name} ${s.id}`.toLowerCase().includes(q))&&(!hf||(hf==='ok'?(s.ok===true):(s.ok!==true))));a.sort((x,y)=>{if(sort==='name')return String(x.name).localeCompare(String(y.name),'de');if(sort==='products')return (Number(y.product_count)||0)-(Number(x.product_count)||0);if(sort==='failures')return (Number(y.failures)||0)-(Number(x.failures)||0);return Number(x.ok===true)-Number(y.ok===true)||(Number(y.failures)||0)-(Number(x.failures)||0)});return a}
'''
new='''function shopRow(s){const watch=s.watch_only===true,ok=s.ok===true;return`<tr><td><b>${esc(s.name||s.id)}</b><div class="tiny">${esc(s.id)}</div></td><td class="${watch?'shopwatch':ok?'shopok':'shopbad'}">${watch?'● WATCH':ok?'● OK':'● PROBLEM'}</td><td>${Number(s.product_count)||0}</td><td>${Number(s.failures)||0}</td><td>${fmtTime(s.last_success)}</td><td>${fmtTime(s.last_failure)}</td><td><div class="error" style="max-width:440px" title="${esc(s.last_error||'')}">${esc(s.last_error||'—')}</div></td></tr>`}
function filteredShops(){const q=$('#shopSearch').value.trim().toLowerCase(),hf=$('#shopHealthFilter').value,sort=$('#shopSort').value;let a=shops.filter(s=>(!q||`${s.name} ${s.id}`.toLowerCase().includes(q))&&(!hf||(hf==='ok'?(s.ok===true):hf==='watch'?(s.watch_only===true):(s.ok!==true&&s.watch_only!==true))));a.sort((x,y)=>{if(sort==='name')return String(x.name).localeCompare(String(y.name),'de');if(sort==='products')return (Number(y.product_count)||0)-(Number(x.product_count)||0);if(sort==='failures')return (Number(y.failures)||0)-(Number(x.failures)||0);const rank=s=>s.ok===true?2:s.watch_only===true?1:0;return rank(x)-rank(y)||(Number(y.failures)||0)-(Number(x.failures)||0)});return a}
'''
if old not in s: raise SystemExit('dashboard shop rows block not found')
s=s.replace(old,new,1)
# Derived health in browser also excludes WATCH.
old="function deriveHealth(){const ok=shops.filter(s=>s.ok===true).length,total=shops.length,bad=total-ok,ratio=total?ok/total:0;return{health:bad===0?'OK':ratio<.5?'FAILED':'DEGRADED',successful_shops:ok,total_shops:total,failed_shops:bad}}"
new="function deriveHealth(){const ok=shops.filter(s=>s.ok===true).length,bad=shops.filter(s=>s.ok!==true&&s.watch_only!==true).length,total=ok+bad,watch=shops.filter(s=>s.watch_only===true).length,ratio=total?ok/total:1;return{health:bad===0?'OK':ratio<.5?'FAILED':'DEGRADED',successful_shops:ok,total_shops:total,failed_shops:bad,watch_shops:watch}}"
if old not in s: raise SystemExit('dashboard deriveHealth not found')
s=s.replace(old,new,1); p.write_text(s,encoding='utf-8')

print('phase 2 problem-shop patch applied')
