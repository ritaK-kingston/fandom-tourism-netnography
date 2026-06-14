"""
Seed list — 60+ curated narrative fan-tourism sources.

Each source describes:
  - id           : short stable identifier
  - tier         : 1 (paper-cited gold), 2 (curated EN), 3 (multilingual), 4 (generic)
  - name         : display name
  - url          : root URL (for crawl) or specific essay URL
  - fandom_tag   : the obvious fandom(s) — empty list = multi/all
  - language     : ISO 639-1
  - strategy     : how to collect:
                     "rss"        — try feed at .../feed/ or .../rss/
                     "sitemap"    — parse sitemap.xml
                     "site_search"— Serper site:DOMAIN <query> queries
                     "single_url" — just this one URL
                     "subreddit"  — Reddit JSON API with strict filters
                     "platform_search" — Serper site:platform.com <native vocab>
  - notes        : free text for the human reader

All these seeds were either (a) cited in the paper, (b) confirmed by web
research to contain narrative-arc fan-tourism essays, or (c) platforms with
a documented active community in the relevant language.
"""

from __future__ import annotations

SEEDS: list[dict] = [
    # ──────────────────────────────────────────────────────────────────────
    # TIER 1 — Gold standard (already cited in the paper)
    # ──────────────────────────────────────────────────────────────────────
    {"id": "t1_paterson",       "tier": 1, "name": "Jacqui Paterson",       "url": "https://jacquipaterson.com",            "fandom_tag": ["harry_potter"],   "language": "en", "strategy": "rss"},
    {"id": "t1_farsickness",    "tier": 1, "name": "Farsickness",           "url": "https://farsicknessblog.com",           "fandom_tag": [],                 "language": "en", "strategy": "rss"},
    {"id": "t1_landlopers",     "tier": 1, "name": "LandLopers",            "url": "https://landlopers.com",                "fandom_tag": [],                 "language": "en", "strategy": "rss"},
    {"id": "t1_biancavalerio",  "tier": 1, "name": "Bianca Valerio",        "url": "https://biancavalerio.com",             "fandom_tag": ["game_of_thrones"],"language": "en", "strategy": "rss"},
    {"id": "t1_sherlockology",  "tier": 1, "name": "Sherlockology",         "url": "https://www.sherlockology.com",         "fandom_tag": ["sherlock"],       "language": "en", "strategy": "site_search"},
    {"id": "t1_irustima",       "tier": 1, "name": "Irustima",              "url": "https://irustima.wordpress.com",        "fandom_tag": ["sherlock"],       "language": "en", "strategy": "rss"},
    {"id": "t1_rhys",           "tier": 1, "name": "Rhys' Pieces",          "url": "https://rhysfunk.com",                  "fandom_tag": ["breaking_bad"],   "language": "en", "strategy": "rss"},
    {"id": "t1_scribalishess",  "tier": 1, "name": "Scribalishess",         "url": "https://scribalishess.com",             "fandom_tag": [],                 "language": "en", "strategy": "rss"},
    {"id": "t1_scifrey",        "tier": 1, "name": "Scifrey (Tumblr)",      "url": "https://scifrey.tumblr.com",            "fandom_tag": ["harry_potter"],   "language": "en", "strategy": "site_search"},
    {"id": "t1_emilis",         "tier": 1, "name": "Em-i-lis",              "url": "https://em-i-lis.com",                  "fandom_tag": ["harry_potter"],   "language": "en", "strategy": "rss"},
    {"id": "t1_vagrantappetite","tier": 1, "name": "Vagrant Appetite",      "url": "https://vagrantappetite.com",           "fandom_tag": ["harry_potter"],   "language": "en", "strategy": "rss"},
    {"id": "t1_gallivantrix",   "tier": 1, "name": "Gallivantrix",          "url": "https://gallivantrix.com",              "fandom_tag": [],                 "language": "en", "strategy": "rss"},
    {"id": "t1_scousebird",     "tier": 1, "name": "Scouse Bird",           "url": "https://scousebirdproblems.com",        "fandom_tag": [],                 "language": "en", "strategy": "rss"},
    {"id": "t1_viajerafilipina","tier": 1, "name": "Viajera Filipina",      "url": "https://viajerafilipina.com",           "fandom_tag": ["harry_potter"],   "language": "en", "strategy": "rss"},
    {"id": "t1_soho_velazquez", "tier": 1, "name": "Soho Magazine — Velázquez", "url": "https://sohomagazine.es",            "fandom_tag": ["breaking_bad"],   "language": "es", "strategy": "site_search"},
    {"id": "t1_5thcrewmember",  "tier": 1, "name": "The 5th Crew Member",   "url": "https://the5thcrewmember.com",          "fandom_tag": ["breaking_bad"],   "language": "en", "strategy": "rss"},
    {"id": "t1_craftynerd",     "tier": 1, "name": "The Crafty Nerd",       "url": "https://thecraftynerd.com",             "fandom_tag": [],                 "language": "en", "strategy": "rss"},
    {"id": "t1_thirdeye",       "tier": 1, "name": "Third Eye Traveller",   "url": "https://thirdeyetraveller.com",         "fandom_tag": ["game_of_thrones"],"language": "en", "strategy": "rss"},
    {"id": "t1_mugglenet",      "tier": 1, "name": "MuggleNet",             "url": "https://www.mugglenet.com",             "fandom_tag": ["harry_potter"],   "language": "en", "strategy": "site_search"},
    {"id": "t1_leahingram",     "tier": 1, "name": "Leah Ingram",           "url": "https://leahingram.com",                "fandom_tag": ["game_of_thrones"],"language": "en", "strategy": "rss"},
    {"id": "t1_ricksteves",     "tier": 1, "name": "Rick Steves Forum",     "url": "https://community.ricksteves.com",      "fandom_tag": ["harry_potter"],   "language": "en", "strategy": "site_search"},
    {"id": "t1_mirandasvs",     "tier": 1, "name": "Mirandas vs The World", "url": "https://mirandasvstheworld.com",        "fandom_tag": [],                 "language": "en", "strategy": "rss"},

    # ──────────────────────────────────────────────────────────────────────
    # TIER 2 — Curated English long-form (new additions)
    # ──────────────────────────────────────────────────────────────────────
    {"id": "t2_madeline",       "tier": 2, "name": "Madeline Elisabeth Anderson", "url": "https://madelineelisabethanderson.com/2018/03/05/a-very-harry-day/", "fandom_tag": ["harry_potter"], "language": "en", "strategy": "single_url"},
    {"id": "t2_latravelfreak",  "tier": 2, "name": "La Travel Freak (Substack)",  "url": "https://latravelfreak.substack.com",                                  "fandom_tag": ["harry_potter"], "language": "en", "strategy": "rss"},
    {"id": "t2_souvenirsmadison","tier": 2,"name": "Souvenirs Madison",           "url": "https://souvenirsmadison.com/2017/02/a-spontaneous-and-spiritual-journey-to-scotland/", "fandom_tag": ["harry_potter"], "language": "en", "strategy": "single_url"},
    {"id": "t2_ruthdelacruz",   "tier": 2, "name": "Ruth de la Cruz",             "url": "https://www.ruthdelacruz.com/2016/01/inside-hogwarts-harry-potter-studio-london.html", "fandom_tag": ["harry_potter"], "language": "en", "strategy": "single_url"},
    {"id": "t2_uglycried",      "tier": 2, "name": "MuggleNet 'Ugly Cried' essay","url": "https://www.mugglenet.com/2016/07/i-ugly-cried-around-the-uk-my-potter-journey/", "fandom_tag": ["harry_potter"], "language": "en", "strategy": "single_url"},
    {"id": "t2_notquitenigella","tier": 2, "name": "Not Quite Nigella – BB road trip","url": "https://www.notquitenigella.com/2014/02/06/breaking-bad-albuquerque/","fandom_tag": ["breaking_bad"], "language": "en", "strategy": "single_url"},
    {"id": "t2_temporaryreststop","tier": 2,"name": "Temporary Rest Stop – BB blog","url": "http://temporaryreststop.blogspot.com",                              "fandom_tag": ["breaking_bad"], "language": "en", "strategy": "site_search"},
    {"id": "t2_dispatchesEU",   "tier": 2, "name": "Dispatches Europe – set-jetter","url": "https://dispatcheseurope.com/confessions-of-a-set-jetter-croatia-game-of-thrones/", "fandom_tag": ["game_of_thrones"], "language": "en", "strategy": "single_url"},
    {"id": "t2_tripsided",      "tier": 2, "name": "Tripsided",                   "url": "https://tripsided.com",                                                "fandom_tag": [],               "language": "en", "strategy": "site_search"},
    {"id": "t2_atlasobscura",   "tier": 2, "name": "Atlas Obscura",               "url": "https://www.atlasobscura.com",                                         "fandom_tag": [],               "language": "en", "strategy": "site_search"},
    {"id": "t2_roadskingdoms",  "tier": 2, "name": "Roads & Kingdoms",            "url": "https://roadsandkingdoms.com",                                         "fandom_tag": [],               "language": "en", "strategy": "site_search"},
    {"id": "t2_r_setjetters",   "tier": 2, "name": "r/setjetters",                "url": "https://www.reddit.com/r/setjetters",                                  "fandom_tag": [],               "language": "en", "strategy": "subreddit"},
    {"id": "t2_r_hp",           "tier": 2, "name": "r/HarryPotter",               "url": "https://www.reddit.com/r/harrypotter",                                 "fandom_tag": ["harry_potter"], "language": "en", "strategy": "subreddit"},
    {"id": "t2_r_bb",           "tier": 2, "name": "r/breakingbad",               "url": "https://www.reddit.com/r/breakingbad",                                 "fandom_tag": ["breaking_bad"], "language": "en", "strategy": "subreddit"},
    {"id": "t2_r_got",          "tier": 2, "name": "r/gameofthrones",             "url": "https://www.reddit.com/r/gameofthrones",                               "fandom_tag": ["game_of_thrones"],"language": "en", "strategy": "subreddit"},
    {"id": "t2_r_sherlock",     "tier": 2, "name": "r/Sherlock",                  "url": "https://www.reddit.com/r/sherlock",                                    "fandom_tag": ["sherlock"],     "language": "en", "strategy": "subreddit"},

    # ──────────────────────────────────────────────────────────────────────
    # TIER 3 — Curated multilingual
    # ──────────────────────────────────────────────────────────────────────

    # Japanese (聖地巡礼)
    {"id": "t3_note_seichi",    "tier": 3, "name": "Note.com – 旅する亜人 (seichi junrei)","url": "https://note.com/seiti_jyunrei", "fandom_tag": [], "language": "ja", "strategy": "site_search"},
    {"id": "t3_hatena_seichi",  "tier": 3, "name": "Hatena Blog – 聖地巡礼 tag",          "url": "https://hatenablog.com",        "fandom_tag": [], "language": "ja", "strategy": "platform_search"},
    {"id": "t3_ameblo_rokechi", "tier": 3, "name": "Ameblo – ロケ地巡り tag",             "url": "https://ameblo.jp",             "fandom_tag": [], "language": "ja", "strategy": "platform_search"},
    {"id": "t3_yahoo_chiebukuro","tier": 3,"name": "Yahoo!知恵袋 long answers",            "url": "https://chiebukuro.yahoo.co.jp","fandom_tag": [], "language": "ja", "strategy": "platform_search"},

    # Chinese (Simplified)
    {"id": "t3_douban_hp",      "tier": 3, "name": "Douban Note 771074365 (HP)",        "url": "https://www.douban.com/note/771074365/", "fandom_tag": ["harry_potter"],"language": "zh","strategy": "single_url"},
    {"id": "t3_douban_got",     "tier": 3, "name": "Douban Note 567487095 (GoT)",       "url": "https://www.douban.com/note/567487095/", "fandom_tag": ["game_of_thrones"],"language": "zh","strategy": "single_url"},
    {"id": "t3_8264",           "tier": 3, "name": "8264.com 一只权游死忠粉 (GoT+HP)",    "url": "https://m.8264.com/findpost-5729116-92953792.html", "fandom_tag": ["game_of_thrones","harry_potter"], "language": "zh","strategy": "single_url"},
    {"id": "t3_xiaohongshu",    "tier": 3, "name": "Xiaohongshu (小红书)",                "url": "https://www.xiaohongshu.com",            "fandom_tag": [], "language": "zh", "strategy": "platform_search"},
    {"id": "t3_mafengwo",       "tier": 3, "name": "Mafengwo (马蜂窝) 游记",              "url": "https://www.mafengwo.cn",                "fandom_tag": [], "language": "zh", "strategy": "platform_search"},
    {"id": "t3_sina_blog",      "tier": 3, "name": "Sina Blog 老鼠皇帝首席村妇",          "url": "https://blog.sina.com.cn/s/blog_543ad8870102yveb.html", "fandom_tag": ["game_of_thrones"], "language": "zh","strategy": "single_url"},

    # Chinese (Traditional)
    {"id": "t3_ivylee_tw",      "tier": 3, "name": "Ivy Lee Travel (TW)",               "url": "https://ivyleetravel.com/2017/11/01/dubrovnik/", "fandom_tag": ["game_of_thrones"], "language": "zh-Hant", "strategy": "single_url"},
    {"id": "t3_pixnet",         "tier": 3, "name": "Pixnet (痞客邦)",                    "url": "https://www.pixnet.net",                  "fandom_tag": [], "language": "zh-Hant", "strategy": "platform_search"},

    # Korean (성지순례)
    {"id": "t3_naver_blog",     "tier": 3, "name": "Naver Blog (성지순례)",              "url": "https://m.blog.naver.com",               "fandom_tag": [], "language": "ko", "strategy": "platform_search"},
    {"id": "t3_tistory",        "tier": 3, "name": "Tistory (성지순례)",                 "url": "https://www.tistory.com",                 "fandom_tag": [], "language": "ko", "strategy": "platform_search"},
    {"id": "t3_brunch",         "tier": 3, "name": "Brunch (brunch.co.kr)",            "url": "https://brunch.co.kr",                    "fandom_tag": [], "language": "ko", "strategy": "platform_search"},

    # Thai (ตามรอย)
    {"id": "t3_pantip_hp",      "tier": 3, "name": "Pantip topic 32063801 (HP)",       "url": "https://pantip.com/topic/32063801",      "fandom_tag": ["harry_potter"],   "language": "th", "strategy": "single_url"},
    {"id": "t3_pantip_got1",    "tier": 3, "name": "Pantip topic 35617471 (GoT)",      "url": "https://pantip.com/topic/35617471",      "fandom_tag": ["game_of_thrones"],"language": "th", "strategy": "single_url"},
    {"id": "t3_pantip_got2",    "tier": 3, "name": "Pantip topic 33995194 (GoT)",      "url": "https://pantip.com/topic/33995194",      "fandom_tag": ["game_of_thrones"],"language": "th", "strategy": "single_url"},
    {"id": "t3_pantip_search",  "tier": 3, "name": "Pantip (ตามรอย search)",            "url": "https://pantip.com",                       "fandom_tag": [], "language": "th", "strategy": "platform_search"},
    {"id": "t3_victorytale",    "tier": 3, "name": "Victory Tale (Thai)",              "url": "https://victorytale.com",                  "fandom_tag": [], "language": "th", "strategy": "site_search"},

    # Other European
    {"id": "t3_medium_michnik", "tier": 3, "name": "Marta Michnik on Medium",          "url": "https://medium.com/@marta.michnik",       "fandom_tag": ["game_of_thrones"], "language": "en", "strategy": "rss"},

    # Tentative — broader Asia / Middle East / Russia
    {"id": "t3_kompasiana",     "tier": 3, "name": "Kompasiana (Indonesian)",          "url": "https://www.kompasiana.com",              "fandom_tag": [], "language": "id", "strategy": "platform_search"},
    {"id": "t3_tinhte",         "tier": 3, "name": "Tinhte.vn (Vietnamese)",           "url": "https://tinhte.vn",                        "fandom_tag": [], "language": "vi", "strategy": "platform_search"},
    {"id": "t3_sasapost",       "tier": 3, "name": "Sasapost (Arabic)",                 "url": "https://www.sasapost.com",                 "fandom_tag": [], "language": "ar", "strategy": "platform_search"},
    {"id": "t3_livejournal_ru", "tier": 3, "name": "LiveJournal RU travel",            "url": "https://www.livejournal.com",              "fandom_tag": [], "language": "ru", "strategy": "platform_search"},

    # ──────────────────────────────────────────────────────────────────────
    # TIER 4 — Aggregator / cross-fandom hubs (broad recall via search)
    # ──────────────────────────────────────────────────────────────────────
    {"id": "t4_medium_search",  "tier": 4, "name": "Medium (cross-fandom tag search)", "url": "https://medium.com",                       "fandom_tag": [], "language": "en", "strategy": "platform_search"},
    {"id": "t4_substack_search","tier": 4, "name": "Substack (travel + fandom search)","url": "https://substack.com",                      "fandom_tag": [], "language": "en", "strategy": "platform_search"},
    {"id": "t4_wordpress",      "tier": 4, "name": "Wordpress.com travel blogs",       "url": "https://wordpress.com",                     "fandom_tag": [], "language": "en", "strategy": "platform_search"},

    # ──────────────────────────────────────────────────────────────────────
    # NEW FANDOMS — Outlander, LOTR, Bridgerton, The Crown, Twilight,
    #               Money Heist, Your Name, Slam Dunk
    # ──────────────────────────────────────────────────────────────────────

    # Outlander — Scotland
    {"id": "f_outlander_reddit","tier": 2, "name": "r/Outlander",                     "url": "https://www.reddit.com/r/Outlander",          "fandom_tag": ["outlander"],         "language": "en", "strategy": "subreddit"},
    {"id": "f_outlander_cast",  "tier": 2, "name": "Outlander Cast",                  "url": "https://www.outlandercast.com",                "fandom_tag": ["outlander"],         "language": "en", "strategy": "rss"},
    {"id": "f_undiscovscot",    "tier": 2, "name": "Undiscovered Scotland",           "url": "https://www.undiscoveredscotland.co.uk",       "fandom_tag": ["outlander"],         "language": "en", "strategy": "site_search"},
    {"id": "f_visitscotland",   "tier": 2, "name": "VisitScotland blog",              "url": "https://www.visitscotland.com",                "fandom_tag": ["outlander"],         "language": "en", "strategy": "site_search"},
    {"id": "f_finding_jamie",   "tier": 2, "name": "Finding Jamie Fraser",            "url": "https://findingjamiefraser.com",               "fandom_tag": ["outlander"],         "language": "en", "strategy": "rss"},

    # Lord of the Rings — New Zealand
    {"id": "f_lotr_reddit",     "tier": 2, "name": "r/lotr",                          "url": "https://www.reddit.com/r/lotr",                "fandom_tag": ["lord_of_the_rings"], "language": "en", "strategy": "subreddit"},
    {"id": "f_lotr_locations",  "tier": 2, "name": "r/LOTR_Travel",                   "url": "https://www.reddit.com/r/LOTR_Travel",         "fandom_tag": ["lord_of_the_rings"], "language": "en", "strategy": "subreddit"},
    {"id": "f_hobbiton",        "tier": 2, "name": "Hobbiton Movie Set blog",         "url": "https://www.hobbitontours.com",                "fandom_tag": ["lord_of_the_rings"], "language": "en", "strategy": "site_search"},
    {"id": "f_newzealand_com",  "tier": 2, "name": "newzealand.com (LOTR pages)",     "url": "https://www.newzealand.com",                   "fandom_tag": ["lord_of_the_rings"], "language": "en", "strategy": "site_search"},

    # Bridgerton — Bath, UK
    {"id": "f_bridgerton_reddit","tier": 2, "name": "r/BridgertonNetflix",            "url": "https://www.reddit.com/r/BridgertonNetflix",   "fandom_tag": ["bridgerton"],        "language": "en", "strategy": "subreddit"},
    {"id": "f_visitbath",       "tier": 2, "name": "VisitBath (Bridgerton)",          "url": "https://visitbath.co.uk",                       "fandom_tag": ["bridgerton"],        "language": "en", "strategy": "site_search"},
    {"id": "f_bath_chronicle",  "tier": 2, "name": "Bath Echo / Chronicle",           "url": "https://bathecho.co.uk",                        "fandom_tag": ["bridgerton"],        "language": "en", "strategy": "site_search"},

    # The Crown
    {"id": "f_thecrown_reddit", "tier": 2, "name": "r/TheCrownNetflix",               "url": "https://www.reddit.com/r/TheCrownNetflix",     "fandom_tag": ["the_crown"],         "language": "en", "strategy": "subreddit"},
    {"id": "f_royalcentral",    "tier": 2, "name": "Royal Central blog",              "url": "https://royalcentral.co.uk",                    "fandom_tag": ["the_crown"],         "language": "en", "strategy": "site_search"},

    # Twilight — Forks WA
    {"id": "f_twilight_reddit", "tier": 2, "name": "r/twilight",                      "url": "https://www.reddit.com/r/twilight",            "fandom_tag": ["twilight"],          "language": "en", "strategy": "subreddit"},
    {"id": "f_forkswa",         "tier": 2, "name": "Forks Washington tourism",        "url": "https://forkswa.com",                            "fandom_tag": ["twilight"],          "language": "en", "strategy": "site_search"},
    {"id": "f_forks_chamber",   "tier": 2, "name": "Forks Chamber of Commerce",       "url": "https://forkschamber.com",                       "fandom_tag": ["twilight"],          "language": "en", "strategy": "site_search"},

    # Money Heist / La Casa de Papel — Madrid (Spanish + English)
    {"id": "f_moneyheist_reddit","tier": 2,"name": "r/LaCasaDePapel",                 "url": "https://www.reddit.com/r/LaCasaDePapel",       "fandom_tag": ["money_heist"],       "language": "en", "strategy": "subreddit"},
    {"id": "f_madrid_secreto",  "tier": 2, "name": "Madrid Secreto",                   "url": "https://madridsecreto.co",                       "fandom_tag": ["money_heist"],       "language": "es", "strategy": "site_search"},
    {"id": "f_esmadrid",        "tier": 2, "name": "esmadrid.com (Madrid official)",   "url": "https://www.esmadrid.com",                       "fandom_tag": ["money_heist"],       "language": "es", "strategy": "site_search"},

    # Your Name (君の名は) — Japanese seichi junrei
    {"id": "f_yourname_jp",     "tier": 3, "name": "Note.com seichi junrei (Your Name)","url": "https://note.com",                                    "fandom_tag": ["your_name"],         "language": "ja", "strategy": "platform_search"},
    {"id": "f_anime_tourism",   "tier": 3, "name": "Anime Tourism Association",       "url": "https://animetourism88.com",                    "fandom_tag": ["your_name","slam_dunk"], "language": "ja", "strategy": "site_search"},
    {"id": "f_yourname_reddit", "tier": 2, "name": "r/KimiNoNaWa",                    "url": "https://www.reddit.com/r/KimiNoNaWa",          "fandom_tag": ["your_name"],         "language": "en", "strategy": "subreddit"},

    # Slam Dunk — Kamakura (Japanese + Korean fan tourism)
    {"id": "f_slamdunk_reddit", "tier": 2, "name": "r/SlamDunk",                      "url": "https://www.reddit.com/r/SlamDunk",            "fandom_tag": ["slam_dunk"],         "language": "en", "strategy": "subreddit"},
    {"id": "f_kamakura_blog",   "tier": 3, "name": "Kamakura tourism blogs",          "url": "https://www.kamakura-info.jp",                  "fandom_tag": ["slam_dunk"],         "language": "ja", "strategy": "site_search"},
]


def by_tier(tier: int) -> list[dict]:
    return [s for s in SEEDS if s["tier"] == tier]


def by_strategy(strategy: str) -> list[dict]:
    return [s for s in SEEDS if s["strategy"] == strategy]


def by_language(language: str) -> list[dict]:
    return [s for s in SEEDS if s["language"] == language]
