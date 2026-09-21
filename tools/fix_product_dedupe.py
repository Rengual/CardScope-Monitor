from pathlib import Path
import json
import re
from urllib.parse import urlsplit, urlunsplit

retired = {
    'squarecard', 'spielwarenkroemer', 'traderonline', 'farmersshop', 'vedes',
    'evocards', 'hawaiicards', 'duoshop', 'keepseven', 'fantasywelt',
    'catchyourcards', 'cherrytcg', 'galaxus', 'kaufland', 'lootcave',
    'nettoonline', 'pocketgames', 'pokeelite', 'pokegeodude', 'pokestorm',
    'tcgdistro', 'mueller', 'cardgameworld',
}


def canonical_url(url):
    clean = str(url or '').split('?', 1)[0].split('#', 1)[0]
    if not clean:
        return clean
    parts = urlsplit(clean)
    path = parts.path
    lower = path.lower()
    marker = '/products/'
    if marker in lower:
        idx = lower.index(marker)
        prefix = path[:idx]
        handle = path[idx:]
        locale = re.match(r'^/([a-z]{2}(?:-[a-z]{2})?)/', prefix, re.I)
        locale_prefix = f'/{locale.group(1)}' if locale else ''
        path = locale_prefix + handle
    return urlunsplit((parts.scheme, parts.netloc, path, '', ''))


monitor_path = Path('monitor.py')
text = monitor_path.read_text(encoding='utf-8')
text = text.replace('    "tcgdistro",\n}', '    "tcgdistro", "mueller", "cardgameworld",\n}', 1)
text = text.replace(
    '        enriched_products[url] = enriched\n',
    '        canonical_url = _canonical_product_url(enriched.get("url") or url)\n'
    '        if not canonical_url:\n'
    '            continue\n'
    '        enriched["url"] = canonical_url\n'
    '        enriched_products[canonical_url] = enriched\n',
    1,
)
old = '''    products = status.get("products", {})
    if isinstance(products, dict):
        status["products"] = {
            url: product for url, product in products.items()
            if product.get("shop_id") not in RETIRED_SHOP_IDS
        }
'''
new = '''    products = status.get("products", {})
    if isinstance(products, dict):
        normalized_products = {}
        for url, product in products.items():
            if not isinstance(product, dict) or product.get("shop_id") in RETIRED_SHOP_IDS:
                continue
            canonical_url = _canonical_product_url(product.get("url") or url)
            if not canonical_url:
                continue
            normalized = dict(product)
            normalized["url"] = canonical_url
            normalized_products[canonical_url] = normalized
        status["products"] = normalized_products
'''
if old in text:
    text = text.replace(old, new, 1)
if 'enriched_products[canonical_url] = enriched' not in text or 'normalized_products = {}' not in text:
    raise SystemExit('monitor patch validation failed')
monitor_path.write_text(text, encoding='utf-8')

merge_path = Path('merge_status.py')
merge = merge_path.read_text(encoding='utf-8')
merge = merge.replace(
    'import json\nimport sys\nfrom pathlib import Path\n',
    'import json\nimport re\nimport sys\nfrom pathlib import Path\nfrom urllib.parse import urlsplit, urlunsplit\n',
    1,
)
merge = re.sub(r'RETIRED_SHOP_IDS = \{[^\n]*\}', 'RETIRED_SHOP_IDS = ' + repr(retired), merge, count=1)
helper = '''

def canonical_product_url(url):
    clean = str(url or "").split("?", 1)[0].split("#", 1)[0]
    if not clean:
        return clean
    parts = urlsplit(clean)
    path = parts.path
    lower = path.lower()
    marker = "/products/"
    if marker in lower:
        marker_index = lower.index(marker)
        prefix = path[:marker_index]
        handle_path = path[marker_index:]
        locale_match = re.match(r"^/([a-z]{2}(?:-[a-z]{2})?)/", prefix, re.I)
        locale_prefix = f"/{locale_match.group(1)}" if locale_match else ""
        path = locale_prefix + handle_path
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))
'''
if 'def canonical_product_url' not in merge:
    merge = merge.replace('\n\ndef products_by_shop(status):\n', helper + '\n\ndef products_by_shop(status):\n', 1)
old = '''    for url, product in status.get("products", {}).items():
        if not isinstance(product, dict):
            continue
        shop_id = product.get("shop_id")
        if shop_id:
            grouped.setdefault(shop_id, {})[url] = product
        else:
            unowned[url] = product
'''
new = '''    for url, product in status.get("products", {}).items():
        if not isinstance(product, dict):
            continue
        canonical_url = canonical_product_url(product.get("url") or url)
        if not canonical_url:
            continue
        normalized = dict(product)
        normalized["url"] = canonical_url
        shop_id = normalized.get("shop_id")
        if shop_id:
            grouped.setdefault(shop_id, {})[canonical_url] = normalized
        else:
            unowned[canonical_url] = normalized
'''
if old in merge:
    merge = merge.replace(old, new, 1)
if 'grouped.setdefault(shop_id, {})[canonical_url]' not in merge:
    raise SystemExit('merge patch validation failed')
merge_path.write_text(merge, encoding='utf-8')

status_path = Path('status.json')
status = json.loads(status_path.read_text(encoding='utf-8'))
shops = status.get('shops', {})
if isinstance(shops, dict):
    status['shops'] = {k: v for k, v in shops.items() if k not in retired}
products = status.get('products', {})
normalized = {}
if isinstance(products, dict):
    for key, product in products.items():
        if not isinstance(product, dict) or product.get('shop_id') in retired:
            continue
        canonical = canonical_url(product.get('url') or key)
        if not canonical:
            continue
        item = dict(product)
        item['url'] = canonical
        normalized[canonical] = item
status['products'] = normalized
import product_catalog
status, _ = product_catalog.enrich_status(status)
status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8')

mentastore_etb = [p for p in normalized.values() if p.get('shop_id') == 'mentastore' and canonical_url(p.get('url')) == 'https://www.mentastore.com/de/products/pokemon-30th-celebration-elite-trainer-box-eng']
if len(mentastore_etb) > 1:
    raise SystemExit(f'Mentastore ETB still duplicated: {len(mentastore_etb)}')
if any(k in status.get('shops', {}) for k in {'mueller', 'cardgameworld'}):
    raise SystemExit('retired shops still present in status')
compile(monitor_path.read_text(encoding='utf-8'), 'monitor.py', 'exec')
compile(merge_path.read_text(encoding='utf-8'), 'merge_status.py', 'exec')
print(f'Dedupe repair validated: {len(status.get("shops", {}))} shops, {len(status.get("products", {}))} listings')
