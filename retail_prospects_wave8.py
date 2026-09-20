WAVE8_PROSPECTS = [
    {
        "id": "bbspiele", "name": "BB-Spiele", "base": "https://www.bb-spiele.de",
        "discovery": "/pokemon",
        "prospect_discoveries": [
            {"path": "/pokemon"},
            {"path": "/pokemonbooster", "english": True},
        ],
    },
    {
        "id": "ccncards", "name": "CCN Cards", "base": "https://www.ccncards.de",
        "discovery": "/pages/pokemon",
        "prospect_discoveries": [
            {"path": "/pages/pokemon"},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "mayenerfantasyland", "name": "Mayener Fantasyland", "base": "https://mayener-fantasyland.de",
        "discovery": "/In-kuerze-Verfuegbar",
        "prospect_discoveries": [
            {"path": "/In-kuerze-Verfuegbar"},
            {"path": "/"},
        ],
    },
    {
        "id": "nettoonline", "name": "Netto Online", "base": "https://www.netto-online.de",
        "discovery": "/angebote/c-N07",
        "prospect_discoveries": [
            {"path": "/angebote/c-N07"},
        ],
    },
    {
        "id": "kaufland", "name": "Kaufland", "base": "https://www.kaufland.de",
        "discovery": "/product/573179383/",
        "prospect_discoveries": [
            {"path": "/product/573179383/"},
        ],
    },
    {
        "id": "pokesynek", "name": "Pokesynek", "base": "https://www.pokesynek.de",
        "discovery": "/",
        "prospect_discoveries": [
            {"path": "/"},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "keepseven", "name": "KEEPSEVEN", "base": "https://keepseven.de",
        "discovery": "/",
        "prospect_discoveries": [
            {"path": "/"},
            {"path": "/?s=30th&post_type=product"},
        ],
    },
    {
        "id": "exclusivecardvault", "name": "Exclusive Cardvault", "base": "https://exclusive-cardvault.de",
        "discovery": "/",
        "prospect_discoveries": [
            {"path": "/"},
            {"path": "/?s=30th&post_type=product"},
        ],
    },
    {
        "id": "akihabaratcg", "name": "Akihabara TCG", "base": "https://akihabara-tcg.de",
        "discovery": "/produkt-kategorie/pokemon-tcg/",
        "prospect_discoveries": [
            {"path": "/produkt-kategorie/pokemon-tcg/"},
            {"path": "/?s=30th&post_type=product"},
        ],
    },
    {
        "id": "akashicards", "name": "Akashi Cards", "base": "https://akashicards.de",
        "discovery": "/collections/pokemon-en",
        "prospect_discoveries": [
            {"path": "/collections/pokemon-en", "english": True},
            {"path": "/collections/pokemon-alle-produkte"},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "pokeprinz", "name": "PokéPrinz", "base": "https://pokeprinz.de",
        "discovery": "/en/collections/englisch",
        "prospect_discoveries": [
            {"path": "/en/collections/englisch", "english": True},
            {"path": "/en/collections/all"},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "lootcave", "name": "Lootcave", "base": "https://lootcave.de",
        "discovery": "/pokemon/",
        "prospect_discoveries": [
            {"path": "/pokemon/"},
            {"path": "/?s=30th&post_type=product"},
        ],
    },
    {
        "id": "playingcards", "name": "playingcards.de", "base": "https://www.playingcards.de",
        "discovery": "/sammelkarten/pokemon.html",
        "prospect_discoveries": [
            {"path": "/sammelkarten/pokemon.html"},
            {"path": "/pokemon.html"},
        ],
    },
    {
        "id": "kleineskarussell", "name": "Kleines Karussell", "base": "https://www.kleineskarussell.de",
        "discovery": "/collections/pokemon",
        "prospect_discoveries": [
            {"path": "/collections/pokemon"},
            {"path": "/search?q=30th&type=product"},
        ],
    },
]

# Concrete known anniversary product pages. They are always checked in addition
# to category/search discovery so retailers with weak internal search are still
# monitored reliably.
WAVE8_DIRECT_SEEDS = {
    "nettoonline": [
        "https://www.netto-online.de/pokemon-tcg-30th-anniversary-celebration-elite-trainer-box-englisch/p-3203254000",
        "https://www.netto-online.de/pok-mon-tcg-30th-celebration-pok-mon-ex-box-greninja-ex-englische-edition/p-3201686000",
        "https://www.netto-online.de/pok-mon-tcg-30th-celebration-pok-mon-ex-box-sylveon-ex-englische-edition/p-3201685000",
        "https://www.netto-online.de/pok-mon-tcg-30th-celebration-binder-collection-englische-edition/p-3201684000",
    ],
    "kaufland": [
        "https://www.kaufland.de/product/573179383/",
        "https://www.kaufland.de/product/573179367/",
        "https://www.kaufland.de/product/573179389/",
        "https://www.kaufland.de/product/569562606/",
        "https://www.kaufland.de/product/573179369/",
    ],
    "pokeprinz": [
        "https://pokeprinz.de/en/products/pokemon-trading-card-game-tcg-30th-celebration-elite-trainer-box-englisch-sealed",
    ],
    "lootcave": [
        "https://lootcave.de/shop/pokemon-30th-celebration-elite-trainer-box/",
        "https://lootcave.de/shop/pokemon-30th-celebration-knock-out-collection/",
    ],
    "playingcards": [
        "https://www.playingcards.de/pokemon-sammelkartenspiel-top-trainer-box-30-jahre-englisch.html",
    ],
    "kleineskarussell": [
        "https://www.kleineskarussell.de/products/erste-partner-kollektion-box-serie-3",
    ],
}
