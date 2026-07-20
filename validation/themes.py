"""
Theme and sub-theme definitions for fan-tourism NLP coding.

Aligned to the paper's interview-derived frame: THREE major themes and SEVEN
sub-themes (Tourism Mgmt paper, Section 5 Findings). Definition statements are
written to mirror the paper's own descriptions so that BERT similarity scoring
reflects the published coding frame rather than an ad-hoc taxonomy.

    Theme 1  Bridging Fiction with Reality
        1a  Sensory Immersion
        1b  Authenticity and the Production World
        1c  Narrative Verification and Re-Framing      (RQ2: loss accommodation)
    Theme 2  Collective Belonging
        2a  Sustained Fan Communities and Performed Fandom
        2b  Fan Communitas and Companionship
    Theme 3  Nostalgia and Reconnection
        3a  Identity Formation and Biographical Reconnection
        3b  Escapism and Coping
"""

THEMES = {
    "bridging_fiction_reality": {
        "label": "Bridging Fiction with Reality",
        "description": (
            "Collapsing the boundary between the screen world and lived "
            "experience by physically entering the places where a series was "
            "made or staged."
        ),
        "subthemes": {
            "sensory_immersion": {
                "label": "Sensory Immersion",
                "description": (
                    "Being at a filming location as a full-body, multisensory "
                    "encounter with a world previously seen only on screen — "
                    "'stepping into' the story, déjà-vu, suspension of reality, "
                    "becoming an insider, walking inside the scene."
                ),
                "keywords": [
                    "stepping into", "felt like I was there", "came to life",
                    "déjà-vu", "suspension of reality", "immersive", "transported",
                    "could almost hear", "as if I were", "walked into",
                    "magical", "surreal", "felt like I had time traveled",
                    "uncanny", "emotional pilgrimage",
                ],
            },
            "authenticity_production": {
                "label": "Authenticity and the Production World",
                "description": (
                    "Interest in behind-the-scenes production processes, sets, "
                    "props, costumes and craftsmanship; a hierarchy of the "
                    "'real' in which indexical contact with the actual filming "
                    "site confers value that replicas cannot, and disappointment "
                    "when a site cannot demonstrate that authenticity."
                ),
                "keywords": [
                    "behind the scenes", "how did they", "is that place real",
                    "attention to detail", "handmade", "authentic", "real sets",
                    "original sets", "props", "costumes", "animatronic",
                    "production", "craftsmanship", "actually filmed",
                    "where it was filmed", "studio tour",
                ],
            },
            "narrative_verification": {
                "label": "Narrative Verification and Re-Framing",
                "description": (
                    "Using the visit to verify and re-frame the fiction and so "
                    "accommodate the loss of an ended series — realising that a "
                    "character's death was merely staged, the set constructed, "
                    "the actors still alive and working, which gives cognitive "
                    "distance from the fictional loss while keeping the emotional "
                    "connection, and a sense of closure or of the story "
                    "continuing in real life after the finale."
                ),
                "keywords": [
                    "come to terms with", "relieved the loss", "sense of closure",
                    "only died in the movie", "didn't completely come to an end",
                    "continuing in real life", "after the series finale",
                    "obituary", "just a replica", "the perfect ending to",
                    "came to terms with this loss", "wanted it to continue",
                ],
            },
        },
    },
    "collective_belonging": {
        "label": "Collective Belonging",
        "description": (
            "The social character of post-series fan tourism — fandom found, "
            "sustained, performed, and shared through visits, which amplifies "
            "the other motivations rather than replacing them."
        ),
        "subthemes": {
            "sustained_community": {
                "label": "Sustained Fan Communities and Performed Fandom",
                "description": (
                    "Fandom as an ongoing way of life that trips feed rather "
                    "than a one-off holiday — fan groups, repeat and annual "
                    "visits, birthdays, transnational friendships — and the "
                    "visit performed for an audience of fellow fans through "
                    "canonical poses, souvenir purchases, photography and "
                    "post-trip sharing and content creation."
                ),
                "keywords": [
                    "fan group", "WhatsApp group", "every month", "every year",
                    "annual", "fifth visit", "return", "tradition", "raving",
                    "took pictures in the same pose", "souvenir", "merchandise",
                    "gift shop", "post-trip", "content", "huge fan",
                    "converted my friends",
                ],
            },
            "communitas_companionship": {
                "label": "Fan Communitas and Companionship",
                "description": (
                    "The immediate sociality of the visit itself: communitas "
                    "among strangers united by shared devotion to the same "
                    "story, and intimate companionship in which the visit is a "
                    "shared project with kin and partners — a joint "
                    "biographical event."
                ),
                "keywords": [
                    "sense of community", "other fans", "among other fans",
                    "fellow fans", "strangers", "different countries", "bonded",
                    "like-minded people", "with my sister", "with my brother",
                    "my mom", "honeymoon", "together", "shared experience",
                    "in our group",
                ],
            },
        },
    },
    "nostalgia_reconnection": {
        "label": "Nostalgia and Reconnection",
        "description": (
            "The biographical and emotional reconnection with formative "
            "experiences and earlier selves; the most emotionally intense and "
            "personally revealing accounts."
        ),
        "subthemes": {
            "identity_reconnection": {
                "label": "Identity Formation and Biographical Reconnection",
                "description": (
                    "The series woven into the fan's developmental history, with "
                    "the visit functioning as a reunion of present and past "
                    "selves and completing arcs that began in childhood — "
                    "near-total identification with characters, a dream held "
                    "since childhood finally coming true, the media text as a "
                    "chapter of one's life story."
                ),
                "keywords": [
                    "grew up with", "childhood", "since I was a kid",
                    "since I was 12", "dream come true", "sculpted me",
                    "who I am today", "part of my childhood",
                    "feels like a second home", "identified so much with",
                    "felt seen", "full circle", "inner child", "obsessed about",
                ],
            },
            "escapism_coping": {
                "label": "Escapism and Coping",
                "description": (
                    "The fandom and the visit explicitly framed as a refuge or "
                    "escape from real-life difficulties — the series as a place "
                    "to escape to when things were happening in the fan's life, "
                    "an emotional resource that helped them get through a hard "
                    "period, a stroke, or depression, and that they needed as an "
                    "escape."
                ),
                "keywords": [
                    "place to escape to", "needed escape", "great place to escape",
                    "escapism", "helped me through", "got me through",
                    "helped because", "kept me going", "a great escape",
                    "refuge", "get away from", "took my mind off",
                ],
            },
        },
    },
}

THEME_KEYS = list(THEMES.keys())
SUBTHEME_KEYS = [
    (theme_key, sub_key)
    for theme_key, theme in THEMES.items()
    for sub_key in theme["subthemes"]
]

# Plutchik-grounded emotion taxonomy with fan-tourism extensions
EMOTION_LABELS = [
    # Plutchik primary
    "joy", "sadness", "anger", "fear", "disgust", "surprise", "trust", "anticipation",
    # Tourism-specific affect
    "nostalgia", "longing", "awe", "wonder", "belonging", "gratitude", "loss", "grief",
]
