WAVE10_PROSPECTS = [
    {
        "id": "sealedcardzz", "name": "SealedCardzz", "base": "https://sealedcardzz.com",
        "discovery": "/collections/pokemon",
        "prospect_discoveries": [
            {"path": "/collections/pokemon"},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "kingbreaktcg", "name": "KingBreakTCG", "base": "https://kingbreaktcg.com",
        "discovery": "/collections/pokemon",
        "prospect_discoveries": [
            {"path": "/collections/pokemon"},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "friendscollective", "name": "Friends Collective", "base": "https://friends-collective.site",
        "discovery": "/de/preorder/pokemon-30th-celebration",
        "prospect_discoveries": [
            {"path": "/de/preorder/pokemon-30th-celebration", "english": True},
        ],
    },
    {
        "id": "mentastore", "name": "Mentastore", "base": "https://www.mentastore.com",
        "discovery": "/de/search?q=30th",
        "prospect_discoveries": [
            {"path": "/de/search?q=30th"},
            {"path": "/de/collections/pokemon"},
        ],
    },
    {
        "id": "xzone", "name": "Xzone.de", "base": "https://www.xzone.de",
        "discovery": "/pokemontcg",
        "prospect_discoveries": [
            {"path": "/pokemontcg", "english": True},
        ],
    },
]

WAVE10_DIRECT_SEEDS = {
    "sealedcardzz": [
        "https://sealedcardzz.com/products/pre-order-pokemon-30th-celebration-sylveon-ex-box-en-kopie",
    ],
    "kingbreaktcg": [
        "https://kingbreaktcg.com/products/pokemon-30th-celebration-elite-trainer-box-englisch-vorbestellung",
    ],
    "friendscollective": [
        "https://friends-collective.site/de/preorder/pokemon-30th-celebration",
    ],
    "mentastore": [
        "https://www.mentastore.com/de/products/pokemon-30th-celebration-elite-trainer-box-eng",
    ],
}
