WAVE11_PROSPECTS = [
    {
        "id": "pokeuri", "name": "PokéUri", "base": "https://pokeuri.ch",
        "discovery": "/collections/pre-order",
        "prospect_discoveries": [
            {"path": "/collections/pre-order"},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "pokecado", "name": "Pokécado", "base": "https://www.pokecado.ch",
        "discovery": "/collections/30th-celebration-kollektion-pokemon-tcg",
        "prospect_discoveries": [
            {"path": "/collections/30th-celebration-kollektion-pokemon-tcg"},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "marogames", "name": "MaRo Games", "base": "https://www.maro-shop.ch",
        "discovery": "/collections/30th-celebration",
        "prospect_discoveries": [
            {"path": "/collections/30th-celebration"},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "amazingtoys", "name": "AMAZINGTOYS", "base": "https://amazingtoys.ch",
        "discovery": "/Neu/Sammelkarten/",
        "prospect_discoveries": [
            {"path": "/Neu/Sammelkarten/"},
            {"path": "/Pokemon/Tin-Boxen/"},
        ],
    },
]

WAVE11_DIRECT_SEEDS = {
    "pokeuri": [
        "https://pokeuri.ch/collections/pre-order",
    ],
    "pokecado": [
        "https://www.pokecado.ch/collections/30th-celebration-kollektion-pokemon-tcg",
    ],
    "marogames": [
        "https://www.maro-shop.ch/products/pokemon-30th-celebration-poster-collection-en",
        "https://www.maro-shop.ch/products/pokemon-30th-celebration-booster-bundle-en",
        "https://www.maro-shop.ch/products/pokemon-30th-celebration-2-pack-blister-en",
    ],
    "amazingtoys": [
        "https://amazingtoys.ch/Pokemon-TCG-30th-Celebration-Elite-Trainer-Box-EN",
        "https://amazingtoys.ch/Pokemon-TCG-30th-Celebration-Booster-Bundle-EN",
        "https://amazingtoys.ch/Pokemon-TCG-30th-Celebration-Poster-Collection-EN",
    ],
}
