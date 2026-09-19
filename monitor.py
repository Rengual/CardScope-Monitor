import json
import os
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup


COLLECTION_URL = "https://cardsrfun.de/en/collections/30th-celebration"
STATUS_FILE = Path("status.json")

NTFY_TOPIC = os.environ["NTFY_TOPIC"]
NTFY_URL = f"https://ntfy.sh/{NTFY_TOPIC}"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/140.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml",
}


def load_old_status():
    if not STATUS_FILE.exists():
        return {}

    try:
        return json.loads(
            STATUS_FILE.read_text(encoding="utf-8")
        )
    except Exception:
        return {}


def save_status(status):
    STATUS_FILE.write_text(
        json.dumps(
            status,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8",
    )


def send_ntfy(title, message):
    response = requests.post(
        NTFY_URL,
        data=message.encode("utf-8"),
        headers={
            "Title": title,
            "Priority": "urgent",
            "Tags": "pokemon,rotating_light",
            "Click": COLLECTION_URL,
        },
        timeout=20,
    )

    response.raise_for_status()


def get_product_links():
    print("Lade CardsRfun-Kollektion...")

    response = requests.get(
        COLLECTION_URL,
        headers=HEADERS,
        timeout=30,
    )

    print("HTTP Status:", response.status_code)
    print("Seitenlänge:", len(response.text))

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "html.parser"
    )

    links = {}

    for link in soup.find_all("a", href=True):

        href = link["href"]

        if "/products/" not in href:
            continue

        url = urljoin(
            "https://cardsrfun.de",
            href
        )

        # Tracking-Parameter entfernen
        url = url.split("?")[0]

        # Produktname aus Link bzw. URL
        text = link.get_text(
            " ",
            strip=True
        )

        if text:
            title = text
        else:
            title = url.rstrip("/").split("/")[-1]

        links[url] = title

    print(
        f"{len(links)} Produktlinks gefunden."
    )

    if not links:
        # Hilfreiche Diagnose
        print(
            "WARNUNG: Keine /products/-Links gefunden."
        )

        print(
            "Erste 500 Zeichen der Seite:"
        )

        print(response.text[:500])

        raise RuntimeError(
            "CardsRfun liefert keine Produktlinks."
        )

    return links


def detect_availability(html):
    """
    Versucht zuerst strukturierte Shopify-Daten
    bzw. JSON-LD zu erkennen.
    """

    soup = BeautifulSoup(
        html,
        "html.parser"
    )

    # -------------------------------------------------
    # 1. JSON-LD
    # -------------------------------------------------

    for script in soup.find_all(
        "script",
        type="application/ld+json"
    ):

        text = script.string or script.get_text()

        if not text:
            continue

        lower = text.lower()

        if (
            "instock" in lower
            or "outofstock" in lower
            or "preorder" in lower
        ):

            if "outofstock" in lower:
                return False

            if "instock" in lower:
                return True

            if "preorder" in lower:
                return False

    # -------------------------------------------------
    # 2. Shopify Produkt-JSON
    # -------------------------------------------------

    lower_html = html.lower()

    # Häufige Shopify-Struktur:
    # "available":true

    available_true = re.search(
        r'"available"\s*:\s*true',
        lower_html
    )

    available_false = re.search(
        r'"available"\s*:\s*false',
        lower_html
    )

    if available_true:
        return True

    if available_false:
        return False

    # -------------------------------------------------
    # 3. Text auf der Seite
    # -------------------------------------------------

    text = soup.get_text(
        " ",
        strip=True
    ).lower()

    # Ausverkauft hat Vorrang
    if any(
        x in text
        for x in [
            "sold out",
            "out of stock",
            "nicht vorrätig",
            "ausverkauft",
        ]
    ):
        return False

    # Bestellbar
    if any(
        x in text
        for x in [
            "add to cart",
            "in den warenkorb",
            "auf lager",
            "in stock",
            "low stock",
            "very low stock",
            "geringer bestand",
        ]
    ):
        return True

    return False


def get_products():

    links = get_product_links()

    products = {}

    for url, link_title in links.items():

        print(
            "Prüfe:",
            url
        )

        try:

            response = requests.get(
                url,
                headers=HEADERS,
                timeout=30,
            )

            response.raise_for_status()

            available = detect_availability(
                response.text
            )

            soup = BeautifulSoup(
                response.text,
                "html.parser"
            )

            # Titel möglichst sauber auslesen
            title_tag = soup.find(
                "h1"
            )

            if title_tag:
                title = title_tag.get_text(
                    " ",
                    strip=True
                )
            else:
                title = link_title

            # Preis
            price = ""

            meta_price = soup.find(
                "meta",
                property="product:price:amount"
            )

            if meta_price:
                price = meta_price.get(
                    "content",
                    ""
                )

            products[url] = {
                "title": title,
                "url": url,
                "available": available,
                "price": price,
            }

        except Exception as error:

            print(
                "Fehler bei",
                url,
                ":",
                error
            )

    if not products:

        raise RuntimeError(
            "Keine Produkte konnten geprüft werden."
        )

    print(
        f"{len(products)} Produkte erfolgreich geprüft."
    )

    return products


def main():

    old = load_old_status()

    current = get_products()

    print(
        f"Aktuell überwacht: "
        f"{len(current)} Produkte"
    )

    # -------------------------------------------------
    # ERSTER LAUF
    # -------------------------------------------------

    if not old:

        save_status(current)

        print(
            "Erster Lauf abgeschlossen."
        )

        print(
            "Aktueller Bestand gespeichert."
        )

        print(
            "Noch keine Benachrichtigungen."
        )

        return

    notifications = []

    # -------------------------------------------------
    # NEUE PRODUKTE
    # -------------------------------------------------

    for url, product in current.items():

        if url not in old:

            print(
                "NEUES PRODUKT:",
                product["title"]
            )

            if product["available"]:

                notifications.append(
                    (
                        "🆕🚨 Neues 30th Celebration Produkt!",
                        format_message(product)
                    )
                )

            continue

        # -------------------------------------------------
        # RESTOCK
        # -------------------------------------------------

        was_available = old[url].get(
            "available",
            False
        )

        is_available = product.get(
            "available",
            False
        )

        if (
            not was_available
            and is_available
        ):

            notifications.append(
                (
                    "🚨 30th Celebration RESTOCK!",
                    format_message(product)
                )
            )

    # -------------------------------------------------
    # NTfy
    # -------------------------------------------------

    for title, message in notifications:

        print()
        print(
            "SENDE NTfy:",
            title
        )

        send_ntfy(
            title,
            message
        )

    save_status(current)

    print()
    print(
        "Fertig."
    )

    print(
        f"Benachrichtigungen: "
        f"{len(notifications)}"
    )


def format_message(product):

    price = product.get(
        "price",
        ""
    )

    price_text = ""

    if price:
        price_text = (
            f"\nPreis: {price} €"
        )

    return (
        f"{product['title']}"
        f"{price_text}"
        f"\n\n"
        f"JETZT BESTELLBAR!\n\n"
        f"{product['url']}"
    )


if __name__ == "__main__":
    main()
