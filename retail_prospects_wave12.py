WAVE12_PROSPECTS = [
    {
        "id": "galaxus", "name": "Galaxus", "base": "https://www.galaxus.de",
        "discovery": "/de/search?q=Pokemon%2030th%20Celebration",
        "prospect_discoveries": [
            {"path": "/de/search?q=Pokemon%2030th%20Celebration"},
            {"path": "/de/s5/tag/sammelkarten-1144"},
        ],
    },
    {
        "id": "elitcg", "name": "ELITCG", "base": "https://elitcg.com",
        "discovery": "/collections/pre-order",
        "prospect_discoveries": [
            {"path": "/collections/pre-order"},
            {"path": "/collections/all"},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "plugstars", "name": "Plugstars", "base": "https://plugstarsath.com",
        "discovery": "/collections/pokemon-tcg-30th-celebration",
        "prospect_discoveries": [
            {"path": "/collections/pokemon-tcg-30th-celebration"},
            {"path": "/collections/pokemon-tcg"},
        ],
    },
    {
        "id": "cardgameworld", "name": "Card Game World", "base": "https://cardgameworld.be",
        "discovery": "/en/",
        "prospect_discoveries": [
            {"path": "/en/", "english": True},
            {"path": "/en/search?controller=search&s=30th+Celebration", "english": True},
        ],
    },
]

WAVE12_DIRECT_SEEDS = {
    "galaxus": [
        "https://www.galaxus.de/de/s5/product/pokemon-30th-celebration-ex-box-englisch-booster-pack-box-set-collection-sammelkarten-74717263",
        "https://www.galaxus.de/de/s5/product/pokemon-30th-anniversary-poster-collection-en-englisch-box-set-collection-sammelkarten-72348006",
        "https://www.galaxus.de/de/s5/product/pokemon-30th-anniversary-2-pack-blister-en-englisch-booster-pack-sammelkarten-72348000",
    ],
    "elitcg": [
        "https://elitcg.com/products/pokemon-tcg-30th-celebration-greninja-ex-box-4-boosters-english",
    ],
    "plugstars": [
        "https://plugstarsath.com/collections/pokemon-tcg-30th-celebration",
    ],
    "cardgameworld": [
        "https://cardgameworld.be/en/home/2980-pokemon-30th-celebration-2-pack-blister-evee-eng-0196214152281.html",
        "https://cardgameworld.be/en/home/2981-pokemon-30th-celebration-elite-trainer-box-eng-0196214144828.html",
        "https://cardgameworld.be/en/home/2982-pokemon-30th-celebration-tin-box-greninja-or-sylveon-0196214146891.html",
        "https://cardgameworld.be/en/products/2984-pokemon-30th-celebration-greninja-ex-box-eng-0196214147157.html",
    ],
}
