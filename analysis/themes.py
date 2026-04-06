"""
Theme and sub-theme definitions for fan-tourism NLP coding.

These correspond directly to the three major themes and their sub-themes
identified in the paper's qualitative analysis:

1. Bridging Fiction with Reality  (4 sub-themes)
2. Nostalgia and Reconnection     (3 sub-themes)
3. Collective Belonging            (3 sub-themes)
"""

THEMES = {
    "bridging_fiction_reality": {
        "label": "Bridging Fiction with Reality",
        "description": (
            "The desire to collapse the boundary between the screen world and "
            "lived experience by physically entering narrative spaces."
        ),
        "subthemes": {
            "sensory_immersion": {
                "label": "Sensory Immersion in Narrative Spaces",
                "description": (
                    "Multisensory experiences at filming locations that bring "
                    "fictional narratives to life — 'stepping into' the world, "
                    "hearing echoes, feeling déjà-vu, suspension of reality."
                ),
                "keywords": [
                    "felt like I was there", "stepping into", "came to life",
                    "déjà-vu", "suspension of reality", "immersive",
                    "could almost hear", "as if I were", "walked into",
                    "magical", "surreal", "transported",
                ],
            },
            "reality_verification": {
                "label": "Accommodating Loss Through Reality Verification",
                "description": (
                    "Separating fictional death from actual reality by seeing "
                    "that locations are constructed sets — paradoxically helping "
                    "fans process character deaths and series endings."
                ),
                "keywords": [
                    "come to terms", "accept", "only died in the movie",
                    "just a fictional place", "pilgrimage", "closure",
                    "dismantled", "no longer there", "buried",
                    "scripted", "constructed", "process",
                ],
            },
            "behind_the_scenes": {
                "label": "Behind-the-Scenes Curiosity and Authenticity-Seeking",
                "description": (
                    "Interest in production processes, material realities, "
                    "craftsmanship — mapping screen space to physical space."
                ),
                "keywords": [
                    "behind the scenes", "how did they", "is that place real",
                    "attention to detail", "handmade", "authentic",
                    "props", "sets", "animatronic", "production",
                    "craftsmanship", "wand boxes", "costumes",
                ],
            },
            "narrative_completion": {
                "label": "Fulfilling Incomplete or Unsatisfactory Endings",
                "description": (
                    "Using visits to complete, extend, or resolve narratives "
                    "the official text left unresolved — participatory storytelling."
                ),
                "keywords": [
                    "wasn't fully developed", "fulfilling", "unresolved",
                    "disappointed with the ending", "my own ending",
                    "extend", "complete", "deepen my comprehension",
                    "relate the scenes", "make sense",
                ],
            },
        },
    },
    "nostalgia_reconnection": {
        "label": "Nostalgia and Reconnection",
        "description": (
            "The biographical and emotional need to reconnect with formative "
            "experiences and earlier selves through place-based encounters."
        ),
        "subthemes": {
            "childhood_identity": {
                "label": "Childhood Memories and Identity Formation",
                "description": (
                    "The series as a formative presence shaping identity — "
                    "visits as encounters with one's developmental history."
                ),
                "keywords": [
                    "grew up with", "childhood", "since I was a kid",
                    "dream come true", "sculpted me", "shaped who I am",
                    "formative", "defined my", "finally visited",
                    "dream since I was", "at last",
                ],
            },
            "escapism_coping": {
                "label": "Escapism and Coping Across Life Phases",
                "description": (
                    "The series as ongoing emotional refuge during difficult "
                    "adult life phases — loss of the series as loss of a "
                    "coping resource."
                ),
                "keywords": [
                    "escape", "away from the real world", "refuge",
                    "helped me through", "difficult time", "coping",
                    "something to look forward to", "keeps me going",
                    "comfort", "safe place", "mental health",
                ],
            },
            "intergenerational": {
                "label": "Intergenerational Transmission of Fandom",
                "description": (
                    "Sharing and perpetuating fandom across generations — "
                    "visits as occasions for intergenerational bonding."
                ),
                "keywords": [
                    "my children", "my kids", "grandchildren", "daughter",
                    "son", "next generation", "passing down", "share with",
                    "family trip", "took them", "re-watch with",
                    "counting the days", "introduce",
                ],
            },
        },
    },
    "collective_belonging": {
        "label": "Collective Belonging",
        "description": (
            "The profoundly social character of post-series fan tourism — "
            "community found, maintained, and created through shared visits."
        ),
        "subthemes": {
            "instant_community": {
                "label": "Instant Connection and Community Formation On-Site",
                "description": (
                    "Rapid, intense connections with strangers united by "
                    "devotion to the same narrative world at filming locations."
                ),
                "keywords": [
                    "sense of community", "other fans", "strangers",
                    "bonded", "geeking out", "fellow fans",
                    "shared experience", "everyone there",
                    "different languages", "from all over the world",
                ],
            },
            "ongoing_community": {
                "label": "Ongoing Fan Communities and Repeated Visitation",
                "description": (
                    "Established fan communities organising repeated visits, "
                    "integrating location tourism into sustained social life."
                ),
                "keywords": [
                    "WhatsApp group", "fan group", "annual visit",
                    "birthday", "tradition", "sisters", "family",
                    "go together", "coordinated", "every year",
                    "membership", "return visit",
                ],
            },
            "shared_grief": {
                "label": "Shared Grief and Collective Coping",
                "description": (
                    "Fan communities managing the emotional aftermath of "
                    "series termination — communal mourning, validation, support."
                ),
                "keywords": [
                    "not alone", "grief", "mourning", "comfort in numbers",
                    "shared loss", "tribute", "memorial", "paying respects",
                    "obituary", "RIP", "miss the show", "post-series depression",
                    "empty", "sad it ended",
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

EMOTION_LABELS = [
    "joy", "nostalgia", "awe", "excitement", "love",
    "sadness", "grief", "loss", "emptiness",
    "belonging", "connection", "gratitude",
    "curiosity", "wonder",
    "frustration", "disappointment",
]
