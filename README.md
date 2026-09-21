# Pokémon 30th Celebration Monitor

GitHub-Actions-Monitor für englische Pokémon TCG **30th Celebration** Listings in deutschen und europäischen Shops.

Überwacht werden ausschließlich:

- Ultra-Premium Collection (UPC), inklusive Day/Night/unspezifizierter Variante sowie Cases,
- Elite Trainer Box (ETB), inklusive Cases,
- Pokémon Center Elite Trainer Box, inklusive Cases.

Andere 30th-Produktfamilien und gemischte Händler-Bundles werden herausgefiltert.

## Laufmodi

- **main** – regulärer schneller Scan
- **blocked** – Retry-Lauf für geblockte/langsame Quellen
- **full** – kompletter Verifikationstest bei manuellem Trigger/Push

## Statuswerte

- `IN_STOCK` – sofort bestellbar
- `LOW_STOCK` – bestellbar, geringer Bestand
- `PREORDER` – echte Vorbestellung geöffnet
- `COMING_SOON` – angekündigt, noch nicht bestellbar
- `OUT_OF_STOCK` – ausverkauft/nicht verfügbar
- `UNKNOWN` – kein belastbares Bestandssignal

`PREORDER` bleibt bewusst getrennt von `available=true`, löst aber bei einem Zustandswechsel oder bei einem neu entdeckten, direkt vorbestellbaren Produkt eine ntfy-Benachrichtigung aus.

## Struktur

- `monitor.py` – einziger öffentlicher Einstiegspunkt, Produktfilter, Health und Alerts
- `monitor_core.py` – HTTP, Status, generische Discovery und Shop-Verarbeitung
- `monitor_discovery.py` – zusätzliche Discovery-Strategien
- `monitor_fallbacks.py` – gemeinsame Fallbacks und Bestandsnormalisierung
- `monitor_retail.py` – Retailer-spezifische Adapter
- `monitor_runtime.py` – Laufmodus und Runtime-Auswahl
- `german_prospects.py` – gemeinsamer Prospect-Adapter und EN/Target-Filter
- `retailer_catalog.py` – zentrale Datenquelle für Händlerdefinitionen und Direct Seeds
- `product_catalog.py` – kanonische UPC-/ETB-Klassifikation
- `merge_status.py` – konfliktfreies Zusammenführen paralleler Statusupdates
- `dashboard/index.html` – Pokémon 30th Control Center

Es gibt keine versionierten `run_monitor_v*`-Ketten und keine `retail_prospects_wave*`-Dateien mehr.

## Shop hinzufügen

Neue Händler werden als Datenblock in `retailer_catalog.py` ergänzt. Runtime- oder Discovery-Code muss dafür nur geändert werden, wenn der Shop tatsächlich eine neue technische Strategie benötigt.

Ein Händler sollte möglichst:

1. Pokémon TCG Sealed führen,
2. eine klare Englisch-Kennzeichnung oder EN-Kategorie besitzen,
3. einen öffentlich erreichbaren Online-Katalog haben.

Erreichbare Shops ohne aktuelles UPC-/ETB-Listing gelten nicht als defekt. Tatsächlich geblockte oder instabile Quellen können über `DEGRADED_PROSPECT_IDS` getrennt behandelt werden.

## Pokémon 30th Control Center

Nach jedem GitHub-Actions-Lauf wird das Artefakt **`pokemon-30th-control-center`** erzeugt. Es enthält einen lokalen Dashboard-Snapshot sowie den aktuellen `status.json`- und `monitor_health.json`-Stand.

## URL-Hygiene

Der Monitor normalisiert Produkt-URLs und Shopify-Collection-Pfade, entfernt Such-/Trackingparameter und führt identische Listings zusammen. Dadurch entstehen keine mehrfachen Statuszeilen für dasselbe Produkt.
