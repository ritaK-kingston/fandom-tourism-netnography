"""
Query generation for the Blog Harvester.

Builds search queries by combining fandom/series terms, filming-location
terms, and visit/emotion indicators across multiple languages.
"""

FANDOMS = {
    "harry_potter": {
        "series": ["harry potter"],
        "locations": [
            "studio tour", "warner bros tour", "leavesden",
            "platform 9 3/4 king's cross", "oxford christ church",
            "alnwick castle", "glenfinnan viaduct", "hogwarts express",
            "shell cottage wales", "wizarding world orlando",
            "dobby's grave freshwater west",
        ],
    },
    "game_of_thrones": {
        "series": ["game of thrones"],
        "locations": [
            "dubrovnik", "belfast northern ireland",
            "dark hedges", "game of thrones studio tour",
            "castle ward winterfell", "tollymore forest",
            "girona spain", "iceland thingvellir",
            "mdina malta", "san juan de gaztelugatxe",
        ],
    },
    "breaking_bad": {
        "series": ["breaking bad"],
        "locations": [
            "albuquerque", "walter white's house",
            "los pollos hermanos", "octopus car wash",
            "breaking bad rv tour", "crossroads motel",
            "to'hajiilee reservation", "dog house drive-in",
        ],
    },
    "sherlock": {
        "series": ["sherlock bbc", "sherlock holmes"],
        "locations": [
            "baker street 221b", "north gower street",
            "st bartholomew's hospital", "speedy's cafe london",
            "cardiff bbc studios", "sherlock museum london",
            "the landmark london", "battersea power station",
        ],
    },
}

# Multilingual query components (ISO 639-1 codes)

LANG_COMPONENTS = {
    "en": {
        "visit":   ["visit", "trip", "pilgrimage", "tour"],
        "blog":    ["blog", "experience", "trip report", "travel diary"],
        "emotion": ['"I felt"', '"I cried"', "emotional", "incredible"],
    },
    "fr": {
        "visit":   ["visite", "voyage", "pèlerinage"],
        "blog":    ["blog", "expérience", "récit de voyage"],
        "emotion": ["émotion", "incroyable", "magique"],
    },
    "de": {
        "visit":   ["besuch", "reise", "pilgerfahrt"],
        "blog":    ["blog", "erfahrung", "reisebericht"],
        "emotion": ["emotional", "unglaublich", "überwältigend"],
    },
    "es": {
        "visit":   ["visita", "viaje", "peregrinación"],
        "blog":    ["blog", "experiencia", "diario de viaje"],
        "emotion": ["emoción", "increíble", "impresionante"],
    },
    "it": {
        "visit":   ["visita", "viaggio", "pellegrinaggio"],
        "blog":    ["blog", "esperienza", "diario di viaggio"],
        "emotion": ["emozione", "incredibile", "commovente"],
    },
    "pt": {
        "visit":   ["visita", "viagem", "peregrinação"],
        "blog":    ["blog", "experiência", "relato de viagem"],
        "emotion": ["emoção", "incrível", "emocionante"],
    },
    "nl": {
        "visit":   ["bezoek", "reis", "pelgrimstocht"],
        "blog":    ["blog", "ervaring", "reisverslag"],
        "emotion": ["emotioneel", "ongelooflijk", "overweldigend"],
    },
    "th": {
        "visit":   ["เยี่ยมชม", "ท่องเที่ยว", "ทริป"],
        "blog":    ["บล็อก", "ประสบการณ์", "รีวิว"],
        "emotion": ["ตื่นเต้น", "ประทับใจ", "น้ำตาซึม"],
    },
    "ja": {
        "visit":   ["聖地巡礼", "ロケ地訪問", "旅行"],
        "blog":    ["ブログ", "体験", "旅行記"],
        "emotion": ["感動", "涙", "興奮"],
    },
    "ko": {
        "visit":   ["성지순례", "촬영지방문", "여행"],
        "blog":    ["블로그", "후기", "여행기"],
        "emotion": ["감동", "눈물", "감격"],
    },
}

SITE_TARGETS = [
    "site:medium.com",
    "site:wordpress.com",
    "site:blogspot.com",
]


def generate_queries(config: dict) -> list[tuple[str, str, str]]:
    """Return a list of (query_string, fandom_key, language) tuples."""

    enabled_langs = config.get("languages", ["en"])
    enabled_fandoms = config.get("fandoms", list(FANDOMS.keys()))
    max_locs = config.get("max_locations_per_fandom", 8)

    queries: list[tuple[str, str, str]] = []

    for fandom_key in enabled_fandoms:
        fandom = FANDOMS.get(fandom_key)
        if fandom is None:
            continue

        locations = fandom["locations"][:max_locs]

        for lang in enabled_langs:
            lc = LANG_COMPONENTS.get(lang)
            if lc is None:
                continue

            series = fandom["series"][0]

            for loc in locations:
                queries.append((
                    f'"{series}" "{loc}" {lc["visit"][0]} {lc["blog"][0]}',
                    fandom_key, lang,
                ))
                queries.append((
                    f'"{series}" "{loc}" {lc["emotion"][0]}',
                    fandom_key, lang,
                ))
                if len(lc["visit"]) > 1 and len(lc["blog"]) > 1:
                    queries.append((
                        f'"{series}" "{loc}" {lc["visit"][1]} {lc["blog"][1]}',
                        fandom_key, lang,
                    ))

            queries.append((
                f'"{series}" filming location {lc["visit"][0]} {lc["blog"][0]}',
                fandom_key, lang,
            ))
            queries.append((
                f'"{series}" filming location {lc["emotion"][0]} {lc["blog"][0]}',
                fandom_key, lang,
            ))

        if "en" in enabled_langs:
            series = fandom["series"][0]
            for site in SITE_TARGETS:
                queries.append((
                    f'{site} "{series}" filming location visit experience',
                    fandom_key, "en",
                ))

    seen: set[str] = set()
    unique: list[tuple[str, str, str]] = []
    for item in queries:
        if item[0] not in seen:
            seen.add(item[0])
            unique.append(item)

    return unique
