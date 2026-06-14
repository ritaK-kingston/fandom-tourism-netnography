"""
Narrative-arc query generation.

The v1 pipeline asked: "does this page mention series + location + visit?"
The v2 pipeline asks:  "does this page contain a narrative arc connecting
                        watching the series → emotional aftermath →
                        decision to visit → being there?"

These queries surface the *kind of writing* we want, not just topical mentions.
Each language has bridge-phrase templates that pre-filter on narrative voice.
"""

from __future__ import annotations

# ──────────────────────────────────────────────────────────────────────
# Fandoms with multilingual canonical names
# ──────────────────────────────────────────────────────────────────────

FANDOM_NAMES = {
    "harry_potter": {
        "en": "harry potter", "es": "harry potter", "fr": "harry potter",
        "de": "harry potter", "it": "harry potter", "pt": "harry potter",
        "nl": "harry potter", "ru": "гарри поттер",
        "ja": "ハリーポッター", "ko": "해리포터",
        "zh": "哈利波特", "zh-Hant": "哈利波特",
        "th": "แฮร์รี่ พอตเตอร์", "id": "harry potter", "vi": "harry potter",
        "ar": "هاري بوتر",
    },
    "game_of_thrones": {
        "en": "game of thrones", "es": "juego de tronos", "fr": "game of thrones",
        "de": "game of thrones", "it": "il trono di spade", "pt": "game of thrones",
        "nl": "game of thrones", "ru": "игра престолов",
        "ja": "ゲームオブスローンズ", "ko": "왕좌의 게임",
        "zh": "权力的游戏", "zh-Hant": "權力的遊戲",
        "th": "เกมออฟโธรนส์", "id": "game of thrones", "vi": "trò chơi vương quyền",
        "ar": "صراع العروش",
    },
    "breaking_bad": {
        "en": "breaking bad", "es": "breaking bad", "fr": "breaking bad",
        "de": "breaking bad", "it": "breaking bad", "pt": "breaking bad",
        "nl": "breaking bad", "ru": "во все тяжкие",
        "ja": "ブレイキングバッド", "ko": "브레이킹 배드",
        "zh": "绝命毒师", "zh-Hant": "絕命毒師",
        "th": "เบรคกิ้งแบด", "id": "breaking bad", "vi": "rẽ trái",
        "ar": "بريكنغ باد",
    },
    "sherlock": {
        "en": "sherlock bbc", "es": "sherlock bbc", "fr": "sherlock bbc",
        "de": "sherlock bbc", "it": "sherlock bbc", "pt": "sherlock bbc",
        "nl": "sherlock bbc", "ru": "шерлок bbc",
        "ja": "シャーロック BBC", "ko": "셜록 BBC",
        "zh": "神探夏洛克", "zh-Hant": "新世紀福爾摩斯",
        "th": "เชอร์ล็อค", "id": "sherlock bbc", "vi": "sherlock bbc",
        "ar": "شيرلوك",
    },
    "outlander": {
        "en": "outlander", "es": "outlander", "fr": "outlander",
        "de": "outlander", "it": "outlander", "pt": "outlander",
        "nl": "outlander", "ru": "чужестранка",
        "ja": "アウトランダー", "ko": "아웃랜더",
        "zh": "外乡人", "zh-Hant": "古戰場傳奇",
        "th": "เอาท์แลนเดอร์", "id": "outlander", "vi": "outlander",
    },
    "lord_of_the_rings": {
        "en": "lord of the rings", "es": "el señor de los anillos", "fr": "le seigneur des anneaux",
        "de": "herr der ringe", "it": "il signore degli anelli", "pt": "senhor dos anéis",
        "nl": "in de ban van de ring", "ru": "властелин колец",
        "ja": "ロード・オブ・ザ・リング", "ko": "반지의 제왕",
        "zh": "指环王", "zh-Hant": "魔戒",
        "th": "เดอะลอร์ดออฟเดอะริงส์", "id": "lord of the rings", "vi": "chúa tể những chiếc nhẫn",
    },
    "bridgerton": {
        "en": "bridgerton", "es": "los bridgerton", "fr": "la chronique des bridgerton",
        "de": "bridgerton", "it": "bridgerton", "pt": "bridgerton",
        "nl": "bridgerton",
        "ja": "ブリジャートン家", "ko": "브리저튼",
        "zh": "布里奇顿", "zh-Hant": "柏捷頓家族",
        "th": "บริดเจอร์ตัน", "id": "bridgerton",
    },
    "the_crown": {
        "en": "the crown netflix", "es": "the crown netflix", "fr": "the crown netflix",
        "de": "the crown netflix", "it": "the crown netflix", "pt": "the crown netflix",
        "ja": "ザ・クラウン", "ko": "더 크라운",
        "zh": "王冠 netflix", "zh-Hant": "王冠 netflix",
        "th": "the crown netflix",
    },
    "twilight": {
        "en": "twilight saga", "es": "crepúsculo", "fr": "twilight",
        "de": "twilight bis(s)", "it": "twilight", "pt": "crepúsculo",
        "nl": "twilight", "ru": "сумерки",
        "ja": "トワイライト", "ko": "트와일라잇",
        "zh": "暮光之城", "zh-Hant": "暮光之城",
        "th": "ทไวไลท์", "id": "twilight",
    },
    "money_heist": {
        "en": "money heist", "es": "la casa de papel", "fr": "la casa de papel",
        "de": "haus des geldes", "it": "la casa di carta", "pt": "la casa de papel",
        "nl": "la casa de papel",
        "ja": "ペーパー・ハウス", "ko": "종이의 집",
        "zh": "纸钞屋", "zh-Hant": "紙房子",
        "th": "ทรชนคนปล้นโลก", "id": "money heist", "vi": "phi vụ triệu đô",
        "ar": "البيت الورقي",
    },
    "your_name": {
        "en": "your name kimi no na wa", "es": "your name", "fr": "your name",
        "de": "your name.", "it": "your name", "pt": "your name",
        "nl": "your name", "ru": "твоё имя",
        "ja": "君の名は", "ko": "너의 이름은",
        "zh": "你的名字", "zh-Hant": "你的名字",
        "th": "หลับตาฝัน ถึงชื่อเธอ", "id": "your name", "vi": "tên cậu là gì",
    },
    "slam_dunk": {
        "en": "slam dunk anime", "es": "slam dunk",
        "fr": "slam dunk", "de": "slam dunk",
        "it": "slam dunk", "pt": "slam dunk",
        "ja": "スラムダンク", "ko": "슬램덩크",
        "zh": "灌篮高手", "zh-Hant": "灌籃高手",
        "th": "สแลมดังก์", "id": "slam dunk", "vi": "cao thủ bóng rổ",
    },
}

# ──────────────────────────────────────────────────────────────────────
# Narrative-bridge phrases per language
# ──────────────────────────────────────────────────────────────────────
# These are the *connectors* between watching the series and visiting the
# location. Their presence is a strong signal of narrative-arc writing.

BRIDGE_PHRASES = {
    "en": [
        '"after I finished watching"',
        '"when the show ended"',
        '"I had to visit"',
        '"I knew I had to"',
        '"couldn\'t stop thinking"',
        '"pilgrimage to"',
        '"finally got to see"',
        '"missing the show"',
        '"post-series"',
        '"my journey"',
        '"travel diary"',
        '"set-jetter"',
        '"emotional pilgrimage"',
    ],
    "es": [
        '"después de terminar"',
        '"cuando la serie terminó"',
        '"tenía que visitar"',
        '"peregrinación"',
        '"diario de viaje"',
        '"emocional"',
    ],
    "fr": [
        '"après avoir terminé"',
        '"quand la série s\'est terminée"',
        '"je devais visiter"',
        '"pèlerinage"',
        '"journal de voyage"',
        '"il fallait que je voie"',
    ],
    "de": [
        '"nach dem Ende der Serie"',
        '"ich musste einfach"',
        '"pilgerfahrt"',
        '"reisetagebuch"',
        '"emotionale reise"',
    ],
    "it": [
        '"dopo aver finito"',
        '"quando la serie è finita"',
        '"dovevo visitare"',
        '"pellegrinaggio"',
        '"diario di viaggio"',
    ],
    "pt": [
        '"depois de terminar"',
        '"quando a série acabou"',
        '"tinha que visitar"',
        '"peregrinação"',
        '"diário de viagem"',
    ],
    "nl": [
        '"na het kijken van"',
        '"toen de serie eindigde"',
        '"ik moest gewoon"',
        '"pelgrimstocht"',
        '"reisdagboek"',
    ],
    "ru": [
        '"после того как я закончил смотреть"',
        '"паломничество"',
        '"путевые заметки"',
    ],
    "ja": [
        '"聖地巡礼"',
        '"ロケ地巡り"',
        '"見終わって"',
        '"旅行記"',
        '"ロス"',  # post-show "loss" in JP fandom slang
    ],
    "ko": [
        '"성지순례"',
        '"촬영지"',
        '"덕질 여행"',
        '"여행기"',
        '"종영 후"',
    ],
    "zh": [
        '"朝圣"',
        '"取景地"',
        '"打卡"',
        '"追剧"',
        '"旅行日记"',
        '"看完以后"',
    ],
    "zh-Hant": [
        '"朝聖"',
        '"取景地"',
        '"打卡"',
        '"追劇"',
        '"旅行日記"',
        '"看完之後"',
    ],
    "th": [
        '"ตามรอย"',
        '"สถานที่ถ่ายทำ"',
        '"ทริป"',
        '"บันทึกการเดินทาง"',
    ],
    "id": [
        '"setelah menonton"',
        '"tempat syuting"',
        '"perjalanan saya"',
    ],
    "vi": [
        '"sau khi xem"',
        '"địa điểm quay phim"',
        '"hành trình của tôi"',
    ],
    "ar": [
        '"بعد مشاهدة"',
        '"مواقع التصوير"',
        '"رحلتي"',
    ],
}

# ──────────────────────────────────────────────────────────────────────
# Native long-form / blog markers per language (limits hits to blog-like content)
# ──────────────────────────────────────────────────────────────────────
LONGFORM_MARKERS = {
    "en": ["blog", '"travel diary"', '"trip report"'],
    "es": ["blog", '"diario de viaje"', '"relato"'],
    "fr": ["blog", '"journal de voyage"', '"récit"'],
    "de": ["blog", '"reisetagebuch"', '"reisebericht"'],
    "it": ["blog", '"diario di viaggio"', '"resoconto"'],
    "pt": ["blog", '"diário de viagem"', '"relato"'],
    "nl": ["blog", '"reisverslag"', '"verhaal"'],
    "ru": ["блог", '"путевые заметки"'],
    "ja": ["ブログ", "旅行記", "体験記"],
    "ko": ["블로그", "여행기", "후기"],
    "zh": ["博客", "游记", "日记"],
    "zh-Hant": ["部落格", "遊記", "日記"],
    "th": ["บล็อก", "บันทึก", "รีวิว"],
    "id": ["blog", '"catatan perjalanan"'],
    "vi": ["blog", '"nhật ký du lịch"'],
    "ar": ["مدونة", '"يوميات السفر"'],
}


def generate_narrative_queries(config: dict) -> list[tuple[str, str, str]]:
    """
    Generate (query, fandom_key, language) tuples.

    Pattern: <bridge_phrase> <fandom_name_native> <longform_marker>
    e.g.   "after I finished watching" "harry potter" "travel diary"
           聖地巡礼 ハリーポッター 旅行記
    """
    enabled_langs = config.get("languages", ["en"])
    enabled_fandoms = config.get("fandoms", list(FANDOM_NAMES.keys()))

    queries: list[tuple[str, str, str]] = []
    seen: set[str] = set()

    for fandom_key in enabled_fandoms:
        if fandom_key not in FANDOM_NAMES:
            continue
        for lang in enabled_langs:
            fandom_term = FANDOM_NAMES[fandom_key].get(lang)
            bridges = BRIDGE_PHRASES.get(lang, [])
            markers = LONGFORM_MARKERS.get(lang, [])
            if not fandom_term or not bridges:
                continue

            # Bridge + fandom + longform marker (most precise)
            for bridge in bridges[:4]:           # top 4 bridge phrases
                for marker in markers[:2]:       # top 2 longform markers
                    q = f'{bridge} "{fandom_term}" {marker}'
                    if q not in seen:
                        seen.add(q)
                        queries.append((q, fandom_key, lang))

            # Bridge + fandom only (broader recall, still narrative)
            for bridge in bridges[:2]:
                q = f'{bridge} "{fandom_term}"'
                if q not in seen:
                    seen.add(q)
                    queries.append((q, fandom_key, lang))

    return queries


def generate_seed_search_queries(seed: dict, fandoms: list[str]) -> list[tuple[str, str, str]]:
    """
    For a seed marked as site_search/platform_search, generate site-scoped
    queries combining the seed's domain with fandom + bridge vocabulary.
    """
    domain = seed["url"].replace("https://", "").replace("http://", "").rstrip("/")
    lang = seed["language"]
    bridges = BRIDGE_PHRASES.get(lang, [])
    queries: list[tuple[str, str, str]] = []

    fandom_filter = seed.get("fandom_tag") or fandoms

    for fandom_key in fandom_filter:
        fandom_term = FANDOM_NAMES.get(fandom_key, {}).get(lang)
        if not fandom_term:
            continue

        # Generic: site:domain fandom
        queries.append((f'site:{domain} "{fandom_term}"', fandom_key, lang))

        # With each bridge phrase
        for bridge in bridges[:3]:
            queries.append((f'site:{domain} {bridge} "{fandom_term}"', fandom_key, lang))

    return queries
