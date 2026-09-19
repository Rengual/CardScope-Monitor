import json
import os
import re
import hashlib
from pathlib import Path

import requests
from bs4 import BeautifulSoup


URL = "https://cardsrfun.de/en/collections/30th-celebration"
STATUS_FILE = Path("status.json")

NTFY_TOPIC = os.environ["NTFY_TOPIC"]
NTFY_URL = f"https://ntfy.sh/{NTFY_TOPIC}"


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/140.0 Safari/537.36"
    )
}


def load_old_status():
    if not STATUS_FILE.exists():
        return {}

    try:
        return json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_status(status):
    STATUS_FILE.write_text(
        json.dumps(status, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


def send_ntfy(title, message, priority="high"):
    headers = {
        "Title": title,
        "Priority": priority,
        "Tags": "pokemon,rotating_light",
        "Click": URL,
    }

    response = requests.post(
        NTFY_URL,
        data=message.encode("utf-8"),
        headers=headers,
        timeout=20,
    )

    response.raise_for_status()


def clean_text(text):
    return re.sub(r"\s+", " ", text).strip()


def get_products():
    response = requests.get(
        URL,
        headers=HEADERS,
        timeout=30,
    )

    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    products = {}

    # Shopify-Produktkarten
    for card in soup.select(
        ".card-wrapper, .product-card-wrapper, .product-card, li.grid__item"
    ):
        link = card.select_one("a[href*='/products/']")
        if not link:
            continue

        href = link.get("href", "").strip()

        if not href:
            continue

        if href.startswith("/"):
            product_url = "https://cardsrfun.de" + href
        else:
            product_url = href

        title_element = card.select_one(
            ".card__heading, .card-information__text, "
            ".full-unstyled-link, h3, h2"
        )

        title = (
            clean_text(title_element.get_text(" ", strip=True))
            if title_element
            else clean_text(link.get_text(" ", strip=True))
        )

        if not title:
            continue

        card_text = clean_text(card.get_text(" ", strip=True))

        # Status erkennen
        lower = card_text.lower()

        if "out of stock" in lower or "nicht vorrätig" in lower:
            status = "out_of_stock"

        elif "coming soon" in lower or "bald erhältlich" in lower:
            status = "coming_soon"

        elif (
            "add to cart" in lower
            or "in den warenkorb" in lower
            or "in stock" in lower
            or "auf lager" in lower
            or "geringer bestand" in lower
            or "limited stock" in lower
        ):
            status = "available"

        else:
            status = "unknown"

        product_id = hashlib.sha256(
            product_url.encode("utf-8")
        ).hexdigest()[:16]

        products[product_id] = {
            "title": title,
            "url": product_url,
            "status": status,
        }

    return products


def main():
    old = load_old_status()
    current = get_products()

    if not current:
        raise RuntimeError(
            "Keine Produkte gefunden. "
            "CardsRfun hat möglicherweise das Seitenlayout geändert."
        )

    # Erster Lauf:
    # Nur den aktuellen Zustand speichern, KEINE 15 Spam-Nachrichten.
    if not old:
        save_status(current)
        print(f"{len(current)} Produkte initial gespeichert.")
        return

    notifications = []

    # Neue Produkte
    for product_id, product in current.items():
        if product_id not in old:
            notifications.append(
                (
                    "🆕 Neues 30th Celebration Produkt",
                    f"{product['title']}\n\n"
                    f"Status: {product['status']}\n"
                    f"{product['url']}"
                )
            )
            continue

        previous = old[product_id]

        old_status = previous.get("status")
        new_status = product.get("status")

        # Nicht verfügbar -> verfügbar
        if (
            old_status != "available"
            and new_status == "available"
        ):
            notifications.append(
                (
                    "🚨 30th Celebration JETZT VERFÜGBAR!",
                    f"{product['title']}\n\n"
                    f"CardsRfun meldet: AUF LAGER\n\n"
                    f"{product['url']}"
                )
            )

        # Statusänderungen Richtung bestellbar
        elif (
            old_status in ("coming_soon", "unknown")
            and new_status == "available"
        ):
            notifications.append(
                (
                    "🚨 30th Celebration JETZT BESTELLBAR!",
                    f"{product['title']}\n\n"
                    f"{product['url']}"
                )
            )

    # Benachrichtigungen senden
    for title, message in notifications:
        print(title)
        print(message)

        send_ntfy(
            title=title,
            message=message,
            priority="urgent",
        )

    save_status(current)

    print(
        f"Prüfung abgeschlossen: "
        f"{len(current)} Produkte, "
        f"{len(notifications)} Benachrichtigungen."
    )


if __name__ == "__main__":
    main()
