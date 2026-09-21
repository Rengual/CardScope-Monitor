from pathlib import Path


def replace_once(path, old, new, label):
    p = Path(path)
    s = p.read_text(encoding='utf-8')
    if old not in s:
        raise SystemExit(f'{label}: block not found in {path}')
    p.write_text(s.replace(old, new, 1), encoding='utf-8')

replace_once(
    'monitor.py',
    'RETAIL_RELAY_HOSTS = {"tcg-love.de", "www.tcg-love.de"}',
    'RETAIL_RELAY_HOSTS = {"tcg-love.de", "www.tcg-love.de", "netto-online.de", "www.netto-online.de"}',
    'monitor relay allowlist',
)
replace_once(
    'private_dashboard/app.py',
    'RETAIL_RELAY_HOSTS = {"tcg-love.de", "www.tcg-love.de"}',
    'RETAIL_RELAY_HOSTS = {"tcg-love.de", "www.tcg-love.de", "netto-online.de", "www.netto-online.de"}',
    'server relay allowlist',
)
replace_once(
    'run_monitor_v5.py',
    '    "nettoonline", "kaufland", "galaxus", "lootcave",',
    '    "kaufland", "galaxus", "lootcave",',
    'remove Netto from WATCH',
)
print('Netto private relay patch applied')
