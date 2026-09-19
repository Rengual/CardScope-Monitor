import json
import os
from pathlib import Path

import requests


COLLECTION_URL = "https://cardsrfun.de/en/collections/30th-celebration"
PRODUCTS_URL = (
    "https://cardsrfun.de/en/collections/30th-celebration/products.json"
    "?limit=250"
)

STATUS_FILE = Path("status.json")

NTFY_TOPIC = os.environ["NTFY_TOPIC"]
NTFY_URL = f"https://ntfy.sh/{NTFY_TOPIC}"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/140.0 Safari/537.36"
    ),
    "Accept": "application/json",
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


def send_ntfy(title, message, priority="urgent"):
    response = requests.post(
        NTFY_URL,
        data=message.encode("utf-8"),
        headers={
            "Title": title,
            "Priority": priority,
            "Tags": "pokemon,rotating_light",
            "Click": COLLECTION_URL,
        },
        timeout=20,
    )

    response.raise_for_status()


def get_products():
    response = requests.get(
        PRODUCTS_URL,
        headers=HEADERS,
        timeout=30,
    )

    response.raise_for_status()

    data = response.json()

    products = data.get("products", [])

    if not products:
        raise RuntimeError(
            "CardsRfun hat keine Produkte zurückgegeben."
        )

    result = {}

    for product in products:
        product_id = str(product["id"])

        title = product.get("title", "Unbekanntes Produkt")

        handle = product.get("handle", "")

        product_url = (
            f"https://cardsrfun.de/en/products/{handle}"
        )

        variants = product.get("variants", [])

        for variant in variants:

            variant_id = str(variant["id"])

            variant_title = variant.get(
                "title",
                "Default",
            )

            available = bool(
                variant.get("available", False)
            )

            price = variant.get(
                "price",
                "",
            )

            key = f"{product_id}-{variant_id}"

            result[key] = {
                "title": title,
                "variant": variant_title,
                "url": product_url,
                "available": available,
                "price": price,
            }

    return result


def main():

    old = load_old_status()

    current = get_products()

    print(
        f"{len(current)} Produktvarianten gefunden."
    )

    # Erster Lauf:
    # Nur aktuellen Zustand speichern.
    if not old:
        save_status(current)

        print(
            "Erster Lauf: Status gespeichert. "
            "Keine Benachrichtigungen gesendet."
        )

        return

    notifications = []

    # Neue Produkte / Varianten
    for key, product in current.items():

        if key not in old:

            if product["available"]:

                notifications.append(
                    (
                        "🆕🚨 Neues Produkt direkt verfügbar!",
                        format_message(product),
                    )
                )

            continue

        previous = old[key]

        was_available = bool(
            previous.get("available", False)
        )

        is_available = bool(
            product.get("available", False)
        )

        # RESTOCK
        if not was_available and is_available:

            notifications.append(
                (
                    "🚨 Pokémon 30th Celebration RESTOCK!",
                    format_message(product),
                )
            )

    # Benachrichtigungen schicken
    for title, message in notifications:

        print()
        print(title)
        print(message)

        send_ntfy(
            title,
            message,
        )

    save_status(current)

    print()
    print(
        f"Fertig. "
        f"{len(notifications)} Benachrichtigungen gesendet."
    )


def format_message(product):

    variant = product["variant"]

    if variant == "Default":
        variant_text = ""
    else:
        variant_text = f"\nVariante: {variant}"

    price = product.get("price", "")

    if price:
        price_text = f"\nPreis: {price} €"
    else:
        price_text = ""

    return (
        f"{product['title']}"
        f"{variant_text}"
        f"{price_text}"
        f"\n\n"
        f"JETZT BESTELLBAR!\n\n"
        f"{product['url']}"
    )


if __name__ == "__main__":
    main()
