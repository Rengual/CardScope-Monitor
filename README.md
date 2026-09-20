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

`PREORDER` bleibt bewusst getrennt von `available=true`, löst aber bei einem Zustandswechsel eine ntfy-Benachrichtigung aus.

## Struktur

- `monitor.py` – Basismonitor, Status und Benachrichtigungen
- `run_monitor_v2.py` / `run_monitor_v3.py` – Kompatibilitäts- und Shop-Sonderlogik
- `run_monitor_v4.py` – produktiver Runner: URL-Hygiene, PREORDER-Logik, Retry-Modi
- `german_prospects.py` – gemeinsamer Prospect-Adapter und EN/Sealed-Filter
- `retail_prospects_registry.py` – zentrale Registry; lädt alle Prospect-Batches automatisch
- `retail_prospects_*.py` – reine Shopdaten/Seeds
- `merge_status.py` – konfliktfreies Zusammenführen paralleler GitHub-Statusupdates

## Shop hinzufügen

Neue Händler kommen als kleiner Datenblock in eine neue `retail_prospects_waveNN.py`. `run_monitor_v4.py` muss dafür nicht mehr geändert werden; die Registry erkennt neue Wave-Dateien automatisch.

Ein Prospect soll möglichst:

1. Pokémon TCG Sealed führen,
2. eine klare Englisch-Kennzeichnung oder EN-Kategorie besitzen,
3. einen öffentlich erreichbaren Online-Katalog haben.

Geblockte, aber wertvolle Händler werden nicht gelöscht, sondern in `DEGRADED_PROSPECT_IDS` der Registry verschoben.

## URL-Hygiene

Der produktive Runner entfernt Shopify-Such-/Trackingparameter wie `_pos`, `_sid`, `_ss` und `variant`, verwirft kaputte escaped URLs und normalisiert den bestehenden Status vor jedem Lauf. Dadurch entstehen keine mehrfachen Statuszeilen für dasselbe Produkt.
