WAVE9_PROSPECTS = [
    {
        "id": "cherrytcg", "name": "CherryTCG", "base": "https://cherrytcg.de",
        "discovery": "/collections/vorbestellungen-pokemon",
        "prospect_discoveries": [
            {"path": "/collections/vorbestellungen-pokemon"},
            {"path": "/collections/pokemon-kollektionen"},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "bayoupokefamily", "name": "BayouPokeFamily", "base": "https://bayoupokefamily.com",
        "discovery": "/collections/englisch",
        "prospect_discoveries": [
            {"path": "/collections/englisch", "english": True},
            {"path": "/collections/vorbestellung"},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "pokeroom", "name": "Pokeroom", "base": "https://pokeroom.shop",
        "discovery": "/product-category/vorbestellungen/",
        "prospect_discoveries": [
            {"path": "/product-category/vorbestellungen/?per_page=48"},
            {"path": "/?s=30th&post_type=product"},
        ],
    },
    {
        "id": "krakencards", "name": "Kraken Cards", "base": "https://krakencards.eu",
        "discovery": "/de/products",
        "prospect_discoveries": [
            {"path": "/de/products"},
            {"path": "/de/search?q=30th"},
        ],
    },
    {
        "id": "epicpanda", "name": "Epic Panda", "base": "https://epicpanda.de",
        "discovery": "/shop/pokemon-30th-celebration-1434c1.html",
        "prospect_discoveries": [
            {"path": "/shop/pokemon-30th-celebration-1434c1.html", "english": True},
            {"path": "/shop/vorbestellung-pokemon-549c1.html"},
        ],
    },
]

WAVE9_DIRECT_SEEDS = {
    "bayoupokefamily": [
        "https://bayoupokefamily.com/products/pokemon-30th-celebration-elite-trainer-box-eng",
        "https://bayoupokefamily.com/products/sealed-case-pokemon-30th-celebration-elite-trainer-box-eng-10-stuck",
        "https://bayoupokefamily.com/products/vorbestellung-pokemon-30th-celebration-ultra-premium-collection-espeon",
        "https://bayoupokefamily.com/products/vorbestellung-pokemon-30th-celebration-ultra-premium-collection-umbreon",
        "https://bayoupokefamily.com/products/vorbestellung-bundle-pokemon-30th-celebration-2-booster-bundle",
    ],
    "krakencards": [
        "https://krakencards.eu/de/products/485294f3-793d-4907-9af4-7a3bae4b998e",
    ],
    "epicpanda": [
        "https://epicpanda.de/shop/pokemon-30th-celebration-binder-collection-38340p.html",
        "https://epicpanda.de/shop/pokemon-30th-celebration-poster-collection-38341p.html",
    ],
}
