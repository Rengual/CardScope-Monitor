# Pokémon 30th Celebration Monitor

GitHub-Actions-Monitor für **englische, versiegelte Pokémon 30th Celebration Produkte** in deutschen und europäischen Shops.

## Laufmodi

- **main** – schnelle, stabile Quellen alle 5 Minuten
- **blocked** – geblockte/langsame Quellen alle 30 Minuten
- **full** – kompletter Verifikationstest bei manuellem Trigger/Push

## Statuswerte

- `IN_STOCK` – sofort bestellbar
- `LOW_STOCK` – bestellbar, geringer Bestand
- `PREORDER` – echte Vorbestellung geöffnet
- `COMING_SOON` – angekündigt, noch nicht bestellbar
- `OUT_OF_STOCK` – ausverkauft/nicht verfügbar
- `UNKNOWN` – kein belastbares Bestandssignal

`PREORDER` bleibt bewusst getrennt von `available=true`, löst aber bei einem Zustandswechsel oder bei einem neu entdeckten, direkt vorbestellbaren Produkt eine ntfy-Benachrichtigung aus.

## Pokémon 30th Control Center

Der Monitor erzeugt nach jedem GitHub-Actions-Lauf ein fertiges Dashboard-Artefakt namens **`pokemon-30th-control-center`**.

So öffnest du es:

1. Im Repository auf **Actions** gehen.
2. Den gewünschten Monitorlauf öffnen.
3. Unten bei **Artifacts** `pokemon-30th-control-center` herunterladen.
4. ZIP entpacken und `index.html` öffnen.

Das Dashboard enthält:

- Gesamtzahl und Health aller Shops,
- Problemshops mit Fehlertext und Fehlerzähler,
- bekannte Produkte und Statusverteilung,
- `IN_STOCK`, `LOW_STOCK`, `PREORDER` und `COMING_SOON` auf einen Blick,
- Produkt- und Shop-Suche,
- Status- und Shopfilter,
- Sortierung nach Status, Shop, Titel und Preis,
- CSV-Export der aktuell gefilterten Produkte.

Die Web-App selbst liegt unter `dashboard/index.html`. Das Workflow-Artefakt enthält zusätzlich eine aktuelle Kopie von `status.json` und, sofern vorhanden, `monitor_health.json`. Dadurch funktioniert der Snapshot ohne Server oder GitHub Pages direkt lokal im Browser.

## Struktur

- `monitor.py` – Basismonitor, Status und Benachrichtigungen
- `run_monitor_v2.py` / `run_monitor_v3.py` – Kompatibilitäts- und Shop-Sonderlogik
- `run_monitor_v4.py` – URL-Hygiene, PREORDER-Logik und Retry-Modi
- `run_monitor_v5.py` – produktiver Runner mit Health-Auswertung, Detailseitenprüfung und neuen PREORDER-Alerts
- `dashboard/index.html` – Pokémon 30th Control Center
- `german_prospects.py` – gemeinsamer Prospect-Adapter und EN/Sealed-Filter
- `retail_prospects_registry.py` – zentrale Registry; lädt alle Prospect-Batches automatisch
- `retail_prospects_*.py` – reine Shopdaten/Seeds
- `merge_status.py` – konfliktfreies Zusammenführen paralleler GitHub-Statusupdates

## Shop hinzufügen

Neue Händler kommen als kleiner Datenblock in eine neue `retail_prospects_waveNN.py`. `run_monitor_v4.py` oder `run_monitor_v5.py` müssen dafür nicht geändert werden; die Registry erkennt neue Wave-Dateien automatisch.

Ein Prospect soll möglichst:

1. Pokémon TCG Sealed führen,
2. eine klare Englisch-Kennzeichnung oder EN-Kategorie besitzen,
3. einen öffentlich erreichbaren Online-Katalog haben.

Geblockte, aber wertvolle Händler werden nicht gelöscht, sondern in `DEGRADED_PROSPECT_IDS` der Registry verschoben.

## URL-Hygiene

Der produktive Runner entfernt Shopify-Such-/Trackingparameter wie `_pos`, `_sid`, `_ss` und `variant`, verwirft kaputte escaped URLs und normalisiert den bestehenden Status vor jedem Lauf. Dadurch entstehen keine mehrfachen Statuszeilen für dasselbe Produkt.
