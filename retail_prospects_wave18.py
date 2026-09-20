WAVE18_PROSPECTS = [
    {
        "id": "spellbookcelle", "name": "Spellbook Celle", "base": "https://spellbook-celle.de",
        "discovery": "/",
        "prospect_discoveries": [
            {"path": "/"},
            {"path": "/search?q=30th&type=product"},
            {"path": "/search?q=Pokemon&type=product"},
        ],
    },
    {
        "id": "trinketmage", "name": "Trinket Mage", "base": "https://trinket-mage.eu",
        "discovery": "/collections/pokemon",
        "prospect_discoveries": [
            {"path": "/collections/pokemon"},
            {"path": "/en/collections/pokemon", "english": True},
            {"path": "/search?q=30th&type=product"},
        ],
    },
    {
        "id": "coolupcards", "name": "CoolUp Cards", "base": "https://coolupcards.com",
        "discovery": "/search?q=Pokemon",
        "prospect_discoveries": [
            {"path": "/search?q=Pokemon"},
            {"path": "/search?q=30th"},
            {"path": "/"},
        ],
    },
    {
        "id": "animany", "name": "Animany", "base": "https://animany.de",
        "discovery": "/shop/",
        "prospect_discoveries": [
            {"path": "/shop/"},
            {"path": "/?s=30th&post_type=product"},
            {"path": "/?s=Pokemon&post_type=product"},
        ],
    },
]

WAVE18_DIRECT_SEEDS = {}
