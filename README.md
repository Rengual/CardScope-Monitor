# CardScope Monitor

Privater Monitor für englische Pokémon-TCG-Listings. Das Dashboard läuft auf **Cloudflare Workers + D1** (kostenloser Tarif ausreichend für den vorgesehenen Umfang). Der eigentliche Shop-Monitor läuft zeitgesteuert über **GitHub Actions**; Benachrichtigungen werden über den geschützten Worker an ntfy weitergeleitet.

## Architektur

- **GitHub Actions** startet den Monitor alle 10 Minuten.
- `cardscope_monitor.py` lädt den letzten Status aus CardScope, setzt einen gemeinsamen D1-Run-Lock, führt `monitor.py` aus und überträgt Status und Health zurück.
- **Cloudflare Worker** liefert das private Dashboard und stellt die API bereit.
- **Cloudflare D1** speichert Status, Health und den atomaren Run-Lock.
- **ntfy** erhält Benachrichtigungen über den authentifizierten Endpunkt `/api/notify`.
- Railway ist für den Betrieb nicht mehr erforderlich.

## Einmalige Einrichtung

### 1. Cloudflare D1-Datenbank erstellen

Im Repository-Verzeichnis:

```bash
npm install
npx wrangler d1 create cardscope-monitor
```

Cloudflare gibt eine `database_id` zurück. Diese ID in `wrangler.jsonc` anstelle von `REPLACE_WITH_D1_DATABASE_ID` eintragen.

Schema anlegen:

```bash
npx wrangler d1 execute cardscope-monitor --remote --file=./cloudflare/schema.sql
```

### 2. Worker-Secrets setzen

Die folgenden Befehle jeweils ausführen. Für `CC_PASSWORD` ein langes, einzigartiges Passwort verwenden. `CC_USER` ist der gewünschte Loginname. `MONITOR_SYNC_SECRET` muss ein eigener langer Zufallswert sein.

```bash
npx wrangler secret put CC_USER
npx wrangler secret put CC_PASSWORD
npx wrangler secret put MONITOR_SYNC_SECRET
npx wrangler secret put NTFY_TOPIC
```

Für `NTFY_TOPIC` den bestehenden privaten ntfy-Topic-Namen verwenden. Die Werte niemals in Git committen.

### 3. Worker veröffentlichen

```bash
npx wrangler deploy
```

Die Worker-Adresse sieht üblicherweise so aus:

`https://cardscope-monitor.<dein-cloudflare-account>.workers.dev`

Die tatsächliche Adresse zeigt Wrangler nach dem Deployment.

### 4. GitHub Actions konfigurieren

Im GitHub-Repository unter **Settings → Secrets and variables → Actions**:

**Repository variable**
- `CONTROL_CENTER_URL` = vollständige Worker-Adresse, z. B. `https://cardscope-monitor.<account>.workers.dev` (ohne abschließenden Slash)

**Repository secrets**
- `MONITOR_SYNC_SECRET` = exakt derselbe Wert wie beim Worker
- `NTFY_TOPIC` = derselbe ntfy-Topic-Name wie beim Worker

Danach den Workflow **CardScope Monitor (Free)** einmal manuell über Actions starten. Der erste erfolgreiche Lauf überträgt den aktuellen Status in D1.

## Login und API

- Dashboard: `/` (HTTP-Basic-Login; Browser merkt sich die Anmeldung)
- Optionaler Magic Login: `/magic/<sha256-token>`
- Healthcheck: `/health`
- Maschinen-Endpunkte: `/api/monitor-state`, `/api/update`, `/api/monitor-lock/acquire`, `/api/monitor-lock/release`, `/api/notify`

Alle Maschinen-Endpunkte verlangen `Authorization: Bearer <MONITOR_SYNC_SECRET>`. Dashboard und JSON-Status sind geschützt. D1-Run-Locks werden atomar vergeben, damit parallele Läufe nicht denselben Status überschreiben.

## Monitoring und Produktumfang

Die Produktauswahl und Shop-Erkennung bleiben in `monitor.py`, `retailer_catalog.py` und `product_catalog.py`. Der Umbau der Hosting-Schicht ändert bewusst nicht die Produktfilter oder Händlerlogik.

Statuswerte:
- `IN_STOCK` – sofort bestellbar
- `PREORDER` – echte Vorbestellung geöffnet
- `COMING_SOON` – angekündigt, noch nicht bestellbar
- `OUT_OF_STOCK` – ausverkauft/nicht verfügbar
- `UNKNOWN` – kein belastbares Bestandssignal

## Lokale Entwicklung

```bash
npm install
npx wrangler d1 execute cardscope-monitor --local --file=./cloudflare/schema.sql
npm run dev
```

Für lokale Tests müssen die Worker-Secrets über eine lokale `.dev.vars`-Datei gesetzt werden. Diese Datei ist nicht einzuchecken.

## Hinweise

- Cloudflare Worker und D1 sind vom Railway-Trial unabhängig.
- Der Worker ist nach dem Deployment erreichbar; das Dashboard zeigt Produktdaten erst, sobald ein Monitorlauf den Status übertragen hat.
- Der GitHub-Actions-Workflow benötigt die oben genannten Secrets und die Variable. Ohne diese Einrichtung startet er nicht erfolgreich.
- Das bisherige Flask-Dashboard bleibt vorerst als Legacy-Datei im Repository, wird vom neuen Worker aber nicht verwendet.
