from pathlib import Path
import runpy
import subprocess

ROOT = Path(__file__).resolve().parents[1]

# Apply the validated structural migration first.
runpy.run_path(str(ROOT / "tools/cleanup_structure_v2.py"), run_name="__main__")

# The GitHub Actions token may not modify workflow files. Keep that change out
# of this action commit; it is applied separately through the GitHub connector.
subprocess.run(
    ["git", "checkout", "--", ".github/workflows/catalog-tests.yml"],
    cwd=ROOT,
    check=True,
)

# Normalize Shopify product identity consistently: locale and collection
# prefixes do not identify different physical products.
runner_path = ROOT / "monitor.py"
text = runner_path.read_text(encoding="utf-8")
text = text.replace(
    "# Preserve an optional locale prefix (/de/, /en/, ...), but remove the\n# collection path so one shop cannot create multiple records for one product.",
    "# Locale and collection prefixes do not change Shopify product identity.\n# Collapse them so one shop cannot create duplicate records for one product.",
    1,
)
old = '''        # /de/collections/foo/products/x -> /de/products/x
        locale_match = re.match(r"^/([a-z]{2}(?:-[a-z]{2})?)/", prefix, re.I)
        locale_prefix = f"/{locale_match.group(1)}" if locale_match else ""
        path = locale_prefix + handle_path
'''
new = '''        # /de/collections/foo/products/x and /de/products/x -> /products/x
        path = handle_path
'''
if old not in text:
    raise RuntimeError("Shopify canonicalization block not found")
text = text.replace(old, new, 1)
runner_path.write_text(text, encoding="utf-8")

print("Final Shopify canonicalization cleanup applied")
