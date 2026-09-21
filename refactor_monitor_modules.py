from pathlib import Path
import re
import textwrap

ROOT = Path(__file__).resolve().parent


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def strip_main(source):
    match = re.search(r'(?m)^if __name__ == ["\']__main__["\']:\s*$', source)
    if match:
        source = source[:match.start()]
    return source.rstrip() + "\n"


def remove_import(source, pattern):
    source, count = re.subn(pattern, "", source, count=1, flags=re.M)
    if count != 1:
        raise RuntimeError(f"Expected exactly one import matching {pattern!r}, found {count}")
    return source


def module_to_layer(source, installer_name, prelude=""):
    source = strip_main(source)
    # Module-level state becomes closure state. A former `global x` inside nested
    # functions therefore becomes `nonlocal x` after the module body is wrapped.
    source = re.sub(r'(?m)^(\s*)global\s+([A-Za-z_][A-Za-z0-9_]*(?:\s*,\s*[A-Za-z_][A-Za-z0-9_]*)*)\s*$', r'\1nonlocal \2', source)
    body = ""
    if prelude:
        body += prelude.rstrip() + "\n\n"
    body += source
    body += "\nreturn _types.SimpleNamespace(**locals())\n"
    return (
        f"\ndef {installer_name}():\n"
        + textwrap.indent(body, "    ")
        + f"\n{installer_name.replace('_install_', '_')} = {installer_name}()\n"
        + f"del {installer_name}\n"
    )


core = strip_main(read("monitor_core.py"))
prospects = strip_main(read("german_prospects.py"))
discovery = remove_import(strip_main(read("monitor_discovery.py")), r'^import monitor_core as monitor\s*\n')
fallbacks = remove_import(strip_main(read("monitor_fallbacks.py")), r'^import monitor_discovery as discovery\s*\n')
retail = remove_import(strip_main(read("monitor_retail.py")), r'^import german_prospects\s*\n')
retail = remove_import(retail, r'^import monitor_fallbacks as fallbacks\s*\n')
runtime = remove_import(strip_main(read("monitor_runtime.py")), r'^import monitor_retail as retail\s*\n')

header = '''"""Single execution engine for the Pokémon 30th monitor.

The former core/discovery/fallback/retail/runtime modules are kept as isolated
internal layers so their state cannot collide, but they now live in one file.
`monitor.py` is the only public runner; `retailer_catalog.py` is the shop data.
"""

import sys as _sys
import types as _types

'''

engine = header + core
engine += "\n# Public self-reference used by the internal compatibility layers.\nmonitor = _sys.modules[__name__]\n"
engine += module_to_layer(prospects, "_install_prospects_layer")
engine += module_to_layer(discovery, "_install_discovery_layer", "monitor = _sys.modules[__name__]")
engine += module_to_layer(fallbacks, "_install_fallbacks_layer", "discovery = _discovery_layer")
engine += module_to_layer(
    retail,
    "_install_retail_layer",
    "german_prospects = _prospects_layer\nfallbacks = _fallbacks_layer",
)
engine += module_to_layer(runtime, "_install_runtime_layer", "retail = _retail_layer")
engine += '''
# Small public API consumed by monitor.py.
_apply_mode = _runtime_layer._apply_mode
_canonical_product_url = _runtime_layer._canonical_product_url
ALL_CONFIGURED_SHOP_IDS = _runtime_layer.ALL_CONFIGURED_SHOP_IDS
'''

(ROOT / "monitor_engine.py").write_text(engine, encoding="utf-8")

runner = read("monitor.py")
runner = runner.replace("import monitor_runtime as runtime", "import monitor_engine as engine")
runner = runner.replace("monitor = runtime.monitor", "monitor = engine.monitor")
runner = runner.replace("runtime.", "engine.")
if "monitor_runtime" in runner or "runtime." in runner:
    raise RuntimeError("monitor.py still contains runtime-layer references")
(ROOT / "monitor.py").write_text(runner, encoding="utf-8")

readme = read("README.md")
structure = '''## Struktur

- `monitor.py` – einziger öffentlicher Einstiegspunkt, Produktfilter, Health und Alerts
- `monitor_engine.py` – HTTP, Discovery, Fallbacks, Händler-Sonderlogik und Laufmodi
- `retailer_catalog.py` – zentrale Datenquelle für Händlerdefinitionen und Direct Seeds
- `product_catalog.py` – kanonische UPC-/ETB-Klassifikation
- `merge_status.py` – konfliktfreies Zusammenführen paralleler Statusupdates
- `dashboard/index.html` – Pokémon 30th Control Center

Die frühere `monitor_core`/`monitor_discovery`/`monitor_fallbacks`/`monitor_retail`/`monitor_runtime`-Kette sowie `german_prospects.py` wurden in `monitor_engine.py` konsolidiert. Es gibt außerdem keine versionierten `run_monitor_v*`-Ketten und keine `retail_prospects_wave*`-Dateien mehr.

'''
readme, count = re.subn(r"## Struktur\n.*?(?=## Shop hinzufügen\n)", structure, readme, flags=re.S)
if count != 1:
    raise RuntimeError(f"README structure section replacement count={count}")
(ROOT / "README.md").write_text(readme, encoding="utf-8")

for old in (
    "monitor_core.py",
    "monitor_discovery.py",
    "monitor_fallbacks.py",
    "monitor_retail.py",
    "monitor_runtime.py",
    "german_prospects.py",
):
    (ROOT / old).unlink()

print("Generated monitor_engine.py and removed legacy monitor modules")
