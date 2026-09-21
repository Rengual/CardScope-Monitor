from pathlib import Path

path = Path("monitor_engine.py")
text = path.read_text(encoding="utf-8")

old = '''    def _clean(url):
        return str(url or "").split("#", 1)[0]
'''

new = '''    def _clean(url):
        value = str(url or "").strip().replace("\\\\/", "/")
        # Some retailer templates expose JSON-escaped absolute product URLs
        # inside href attributes. After urljoin() this can look like
        # https://shop/base/\\"https://shop/product\\". Prefer the embedded
        # absolute URL and strip only transport escaping; keep query strings.
        matches = re.findall(r"https?://[^\\s\\\"'<>]+", value)
        if len(matches) > 1:
            value = matches[-1]
        value = value.strip(" \\t\\r\\n\\\\\\\"'")
        return value.split("#", 1)[0]
'''

if old not in text:
    raise SystemExit("_clean anchor not found")

path.write_text(text.replace(old, new, 1), encoding="utf-8")
print("monitor_engine.py patched")
