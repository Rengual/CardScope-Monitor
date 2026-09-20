# Private Pokémon 30th Control Center

Dieser Webdienst stellt das vorhandene Dashboard hinter einer eigenen Anmeldung bereit. Die aktuellen Daten und das Dashboard werden serverseitig aus dem privaten GitHub-Repository geladen. Geheimnisse werden nur als Server-Umgebungsvariablen gesetzt und niemals an den Browser ausgeliefert.

## Benötigte Umgebungsvariablen

- `CONTROL_CENTER_USER` – frei wählbarer Loginname
- `CONTROL_CENTER_PASSWORD` – starkes, nur hierfür verwendetes Passwort
- `GITHUB_READ_TOKEN` – Fine-grained GitHub Personal Access Token mit **Contents: Read-only** ausschließlich für `Rengual/Cardsrfun-monitor`
- optional `CONTROL_CENTER_SESSION_SECRET` – zusätzlicher zufälliger Session-Schlüssel
- optional `GITHUB_REPOSITORY` – Standard: `Rengual/Cardsrfun-monitor`
- optional `GITHUB_BRANCH` – Standard: `main`
- optional `CONTROL_CENTER_CACHE_SECONDS` – Standard: `30`

Der Server nutzt automatisch die von Railway gesetzte Variable `PORT`.

## Start

`python main.py`

## Sicherheit

- Login-Cookie: `HttpOnly`, `Secure`, `SameSite=Strict`
- serverseitiger Zugriff auf das private GitHub-Repository
- keine GitHub-Tokens oder Passwörter im HTML/JavaScript
- Rate-Limit für fehlgeschlagene Anmeldungen
- `Cache-Control: no-store` und restriktive Security-Header
