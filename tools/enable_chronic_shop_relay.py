from pathlib import Path

path = Path('monitor_engine.py')
text = path.read_text(encoding='utf-8')
old = 'RETAIL_RELAY_HOSTS = {"tcg-love.de", "www.tcg-love.de", "netto-online.de", "www.netto-online.de"}'
new = 'RETAIL_RELAY_HOSTS = {"tcg-love.de", "www.tcg-love.de", "netto-online.de", "www.netto-online.de", "mueller.de", "www.mueller.de", "cardgameworld.be", "www.cardgameworld.be"}'
if old not in text:
    raise SystemExit('relay host anchor not found')
path.write_text(text.replace(old, new, 1), encoding='utf-8')
print('Enabled Railway relay for Mueller and Card Game World')
