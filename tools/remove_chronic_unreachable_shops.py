import ast
import json
from pathlib import Path
from pprint import pformat

REMOVE_IDS = {"mueller", "cardgameworld"}
REMOVE_NAMES = {"MÜLLER", "Müller", "Card Game World"}


def replace_literal_assignment(path: Path, name: str, transform):
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    matches = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            matches.append(node)
    if len(matches) != 1:
        raise SystemExit(f"{path}: expected exactly one {name} assignment, found {len(matches)}")
    node = matches[0]
    value = ast.literal_eval(node.value)
    new_value = transform(value)
    indent = " " * node.col_offset
    rendered = pformat(new_value, width=120, sort_dicts=False)
    replacement = f"{indent}{name} = " + rendered.replace("\n", "\n" + indent)
    lines = text.splitlines(keepends=True)
    start = node.lineno - 1
    end = node.end_lineno
    newline = "\n" if lines[start].endswith("\n") else ""
    lines[start:end] = [replacement + newline]
    path.write_text("".join(lines), encoding="utf-8")


# 1) Remove both shops from the consolidated retailer catalog and direct seeds.
catalog = Path("retailer_catalog.py")
replace_literal_assignment(catalog, "ALL_PROSPECTS", lambda rows: [r for r in rows if r.get("id") not in REMOVE_IDS])
replace_literal_assignment(catalog, "DIRECT_SEEDS", lambda seeds: {k: v for k, v in seeds.items() if k not in REMOVE_IDS})

# 2) Remove Müller from the historical in-engine prospect list, then remove its dedicated runtime layer.
engine = Path("monitor_engine.py")
replace_literal_assignment(engine, "PROSPECTS", lambda rows: [r for r in rows if r.get("id") not in REMOVE_IDS])
text = engine.read_text(encoding="utf-8")
old_hosts = 'RETAIL_RELAY_HOSTS = {"tcg-love.de", "www.tcg-love.de", "netto-online.de", "www.netto-online.de", "mueller.de", "www.mueller.de", "cardgameworld.be", "www.cardgameworld.be"}'
new_hosts = 'RETAIL_RELAY_HOSTS = {"tcg-love.de", "www.tcg-love.de", "netto-online.de", "www.netto-online.de"}'
if old_hosts not in text:
    raise SystemExit("relay host line not found")
text = text.replace(old_hosts, new_hosts, 1)

start_marker = "    MUELLER_DISCOVERY_PATHS = [\n"
end_marker = "    monitor.inspect_product = inspect_with_mueller_reader\n"
start = text.find(start_marker)
end = text.find(end_marker, start)
if start < 0 or end < 0:
    raise SystemExit("Müller special-code block not found")
end += len(end_marker)
replacement = '''    def inspect_with_retail_guards(shop, url, link_title):
        # Gildis' 30th category page is a collection, not a product.
        if shop.get("id") == "gildis":
            path = urlparse(url).path.rstrip("/").lower()
            if path == "/en/pokemon-tcg/30th-celebration":
                return None
        return BASE_INSPECT_V3(shop, url, link_title)


    monitor.discover_product_links = BASE_DISCOVER_V3
    monitor.inspect_product = inspect_with_retail_guards
'''
text = text[:start] + replacement + text[end:]
text = text.replace(
    "    # Confirmed GitHub-runner problem shops. They are retried every 30 minutes\n"
    "    # instead of slowing down every five-minute scan. Müller is intentionally not\n"
    "    # here: its direct pages return 403 from GitHub, but the public reader fallback\n"
    "    # is confirmed to work for both category and product pages.\n",
    "    # Confirmed GitHub-runner problem shops. They are retried every 30 minutes\n"
    "    # instead of slowing down every five-minute scan.\n",
    1,
)
engine.write_text(text, encoding="utf-8")

# 3) Purge persisted shop/product records so removed shops cannot linger in the dashboard.
status_path = Path("status.json")
if status_path.exists():
    data = json.loads(status_path.read_text(encoding="utf-8"))
    shops = data.get("shops", {})
    for shop_id in REMOVE_IDS:
        shops.pop(shop_id, None)
    products = data.get("products", {})
    data["products"] = {
        key: product for key, product in products.items()
        if str(product.get("shop_id", "")) not in REMOVE_IDS
        and str(product.get("shop", "")) not in REMOVE_NAMES
    }
    status_path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

health_path = Path("monitor_health.json")
if health_path.exists():
    data = json.loads(health_path.read_text(encoding="utf-8"))
    data["failed"] = [item for item in data.get("failed", []) if item.get("id") not in REMOVE_IDS]
    timings = data.get("shop_timings_ms", {})
    for shop_id in REMOVE_IDS:
        timings.pop(shop_id, None)
    data["slowest_shops"] = [item for item in data.get("slowest_shops", []) if item.get("id") not in REMOVE_IDS]
    # Counts will be authoritatively refreshed by the validation monitor run.
    health_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# 4) Strong guard: no active source/config reference to the removed IDs remains.
for path in (Path("retailer_catalog.py"), Path("monitor_engine.py")):
    lowered = path.read_text(encoding="utf-8").lower()
    for needle in ("mueller", "cardgameworld"):
        if needle in lowered:
            raise SystemExit(f"stale {needle} reference remains in {path}")

print("Removed chronic unreachable shops: mueller, cardgameworld")
