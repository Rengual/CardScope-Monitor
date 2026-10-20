# Pokémon 30th Celebration Monitor

Privater Railway-Monitor für englische Pokémon-TCG-**30th Celebration**-Listings in deutschen und europäischen Shops.

Überwacht werden ausschließlich:

- Ultra-Premium Collection (UPC), inklusive Day/Night/unspezifizierter Variante sowie Cases,
- Elite Trainer Box (ETB), inklusive Cases,
- Pokémon Center Elite Trainer Box, inklusive Cases.

Andere 30th-Produktfamilien, nicht-englische Listings und gemischte Händler-Bundles werden herausgefiltert.

## Aktuelle Architektur

Der Monitor läuft absichtlich einfach:

- **ein Lauf** für alle aktiven Shops,
- **sequenziell**,
- **direkter HTTP-Zugriff** auf die Händler,
- **keine Proxy-Ketten**,
- **keine Fallback-Worker**,
- **keine separaten Blocked-/Retry-Läufe**,
- **keine parallelen Shop-Worker**.

Railway startet `railway_monitor.py` alle fünf Minuten. Dieser Wrapper übernimmt nur:

1. Status vom privaten Control Center laden,
2. Run-Lock setzen,
3. `monitor.py` einmal vollständig ausführen,
4. Datenqualität und bekannte externe Händlerblockaden klassifizieren,
5. echte ntfy-Benachrichtigungen zuverlässig über das Control Center zustellen,
6. den neuen Status wieder ins Control Center schreiben.

## Statuswerte

- `IN_STOCK` – sofort bestellbar
- `PREORDER` – echte Vorbestellung geöffnet
- `COMING_SOON` – angekündigt, noch nicht bestellbar
- `OUT_OF_STOCK` – ausverkauft/nicht verfügbar
- `UNKNOWN` – kein belastbares Bestandssignal

`available=true` gilt nur für `IN_STOCK` und `PREORDER`.

## Preise und Währungen

Preise werden zusammen mit ihrer tatsächlichen Währung gespeichert und angezeigt. Der Daten-Audit prüft aktuell auf:

- fehlende Preise,
- fehlende oder unerwartete Währungen,
- unbekannte Verfügbarkeitszustände,
- inkonsistente `available`-Flags,
- unbekannte Case-Mengen.

Unterstützte Währungen sind derzeit `EUR`, `CHF`, `PLN`, `GBP`, `USD` und `CAD`.

## Extern blockierte Händler

Einige Händler blockieren Railway-/Datacenter-Traffic trotz normalem Direktzugriff. Diese Shops bleiben im normalen Gesamtlauf und werden als `BLOCKED_BY_RETAILER` gekennzeichnet. Sie zählen getrennt von echten Monitorfehlern.

Wenn ein zuvor extern blockierter Händler wieder direkt aus Railway erreichbar ist, wird einmalig eine ntfy-Meldung gesendet und der Shop automatisch wieder normal überwacht.

## Relevante Dateien

- `monitor.py` – Discovery, Produktprüfung, Preis/Status und Änderungsalarme
- `railway_monitor.py` – Railway-Wrapper, Run-Lock, State-Sync, Daten-Audit und zuverlässige ntfy-Zustellung
- `retailer_catalog.py` – Händler-Datenquelle
- `product_catalog.py` – kanonische UPC-/ETB-Klassifikation
- `private_dashboard/` – privates Control Center und ntfy-Relay
- `catalog_audit.py` – manueller Audit des versionierten Datenbestands
- `test_product_catalog.py` / `test_monitor_structure.py` – Struktur- und Katalogtests

## Shop hinzufügen

Neue Händler werden primär als Datenblock in `retailer_catalog.py` ergänzt. Runtime-Code wird nur geändert, wenn ein Shop technisch tatsächlich eine neue, weiterhin direkte Strategie benötigt.

Ein Händler sollte möglichst:

1. Pokémon TCG Sealed führen,
2. eine klare Englisch-Kennzeichnung oder EN-Kategorie besitzen,
3. einen öffentlich erreichbaren Online-Katalog haben.

Ein erreichbarer Shop ohne aktuelles 30th-UPC-/ETB-Listing ist kein Fehler.

## Teilfehler bei Produktseiten

Scheitert eine Produktabfrage, wird der Shop als fehlerhaft gemeldet. Erfolgreich geprüfte Produkte werden trotzdem aktualisiert; fehlgeschlagene bekannte Listings behalten ihren letzten Prüfzeitpunkt und werden mit `stale: true` markiert. Erfolgreich ausgeschlossene Listings werden entfernt. Der nächste erfolgreiche Abruf ersetzt den veralteten Stand automatisch.

## Prüfung gegen Händlerseiten (1. Oktober 2026)

Die Extraktion wurde gegen 67 gespeicherte Produktseiten aus einer Prüfung von 44 Shops sowie 12 zusätzliche frische Seitenabrufe geprüft. Das ersetzt keinen vollständigen Checkout-Test und ist kein Nachweis, dass alle 157 Shops vollständig erfasst sind.

- Titel und strukturierte Angebote werden dem Hauptprodukt zugeordnet; Cookie-Überschriften, Empfehlungen und allgemeine FAQs liefern keinen Produktstatus.
- Ein bestellbares Produkt mit ausdrücklichem Vorbestellhinweis wird als `PREORDER` erkannt. Ausverkaufte Vorbestellungen bleiben `OUT_OF_STOCK`.
- Preise werden nur aus produktbezogenen Quellen übernommen. Ohne belastbaren Preis bleibt das Feld leer; ein angekündigter Preis wird entsprechend markiert.
- Explizite Sprachangaben am Produkt werden berücksichtigt. Live-Break-Angebote und gemischte UPC-/Booster-Bundles sind ausgeschlossen. Ohne explizite Sprachangabe bleibt die historische Englisch-Annahme bestehen; das ist kein unabhängiger Sprachnachweis.
- Eindeutig benannte Varianten mit eigenen strukturierten Angeboten werden aus derselben Seite getrennt erfasst, einschließlich eigener Preise, Bestände und Mengen. Nicht identifizierbare Varianten werden nicht geraten.
- Das Dashboard zeigt fehlende Preise nicht als null an und schließt veraltete Bestände aus der Übersicht aktuell bestellbarer Angebote aus.

Regressionstests: `python -m unittest discover -v`.


## Neue europäische Handelsketten (20. Oktober 2026)

Zusätzlich zu den bisherigen Shops sind Smyths NL, bol.com (nur Eigenverkauf),
DreamLand BE, Intertoys NL, King Jouet FR, føtex, Bilka, BR, Prisma,
Verkkokauppa.com und Webhallen registriert. Outland NO wird ebenfalls
beobachtet, gehört aber **nicht** zur EU.

Die Produktauswahl bleibt bewusst unverändert: nur englische 30th Celebration
UPCs (Day/Night/alle UPC-Varianten und Cases) sowie ETBs einschließlich
Pokémon-Center-Version und Cases. Für belegte 30th-ETB-Produktseiten werden
fest eingetragene Produkt-URLs zusätzlich zu Händlerseiten geprüft, weil manche
Kataloge im Client gerendert werden. Das ist kein separater Worker.

Wichtig: Neu eingetragen heißt nicht automatisch erfolgreich aus Railway
erreichbar oder nach Deutschland lieferbar. Die Shops werden nach dem ersten
Lauf anhand ihrer HTTP-Statuswerte bewertet. Bol-Angebote ohne eindeutigen
Nachweis des Eigenverkaufs werden konservativ verworfen. Preise sind tatsächliche
Händlerpreise; aus dem bloßen Eintrag wird keine UVP-Garantie abgeleitet.
Für skandinavische Händler werden DKK, SEK und NOK getrennt gespeichert.
