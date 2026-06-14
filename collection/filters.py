"""
Multi-stage narrative filter.

Replaces the loose v1 filter (length + first-person + location mention) with
a four-stage gauntlet designed to catch only the narrative-arc essays we want.

Stage 1. LENGTH & FORM         — minimum word count, paragraphs, first-person density
Stage 2. CO-OCCURRENCE         — series + consumption + visit terms co-occur within a window
Stage 3. BRIDGE PHRASE         — at least one narrative-bridge phrase present
Stage 4. ANTI-PATTERNS         — exclude filmmaker / commercial / plot-recap content

Each stage records its verdict and reason in the returned dict for transparency.
"""

from __future__ import annotations

import re
from typing import Iterable

from langdetect import detect as detect_language, LangDetectException

# ──────────────────────────────────────────────────────────────────────
# Linguistic resources per language
# ──────────────────────────────────────────────────────────────────────

FIRST_PERSON = {
    "en": [r"\bi\b", r"\bmy\b", r"\bwe\b", r"\bour\b", r"\bi'm\b", r"\bi've\b", r"\bme\b", r"\bmyself\b"],
    "fr": [r"\bje\b", r"\bj'", r"\bnous\b", r"\bmon\b", r"\bma\b", r"\bmes\b", r"\bnotre\b"],
    "de": [r"\bich\b", r"\bwir\b", r"\bmein", r"\bunser", r"\bmich\b"],
    "es": [r"\byo\b", r"\bnosotros\b", r"\bmi\b", r"\bmis\b", r"\bnuestro", r"\bmí\b"],
    "it": [r"\bio\b", r"\bnoi\b", r"\bmio\b", r"\bmia\b", r"\bnostro", r"\bme\b"],
    "pt": [r"\beu\b", r"\bnós\b", r"\bmeu\b", r"\bminha\b", r"\bnosso"],
    "nl": [r"\bik\b", r"\bwij\b", r"\bmijn\b", r"\bons\b", r"\bme\b"],
    "ru": ["я ", "мы ", "мне ", "мой ", "наш"],
    # CJK languages are pro-drop — expanded lists cover common inflections so
    # filter doesn't reject genuine personal narratives that lack explicit
    # pronoun subjects. Substring match (no \b) — characters are safe.
    "ja": ["私", "僕", "俺", "わたし", "ぼく", "我", "うち", "自分",
           "私たち", "僕ら", "俺たち"],
    "ko": ["나는", "나도", "나의", "나를", "나와", "나만",
           "저는", "저도", "저의", "저를", "저와", "저만",
           "내가", "내", "내게", "내겐",
           "제가", "제게",
           "우리", "우린", "우리가", "우리는", "우리도", "우리의", "우리를"],
    "zh": ["我", "我们", "我的", "咱", "咱们"],
    "zh-Hant": ["我", "我們", "我的", "咱", "咱們"],
    "th": ["ฉัน", "ผม", "เรา", "ดิฉัน", "ตัวเอง", "ผู้เขียน"],
    "id": ["saya", "aku", "kami", "kita"],
    "vi": ["tôi", "mình", "chúng tôi", "em "],
    "ar": ["أنا", "نحن", "لي", "لنا"],
}

# Consumption / fandom-self-identifier terms.
# For Latin-script we require co-occurrence with a SHOW WORD ("show", "series",
# "season", "episode" or a fandom name) in the same sentence — too many of
# these are generic English words. CJK terms remain substring-only.
CONSUMPTION_TERMS_STRICT = {
    # tokens that must appear *as words* AND in the same sentence as a show word
    "en": ["watched", "watching", "binged", "rewatched", "obsessed", "addicted",
           "devoured", "hooked", "fan", "fans", "fanatic"],
    "es": ["vi", "viendo", "obsesionado", "adicto", "fan", "fans"],
    "fr": ["regardé", "regardais", "obsédé", "fan", "fans"],
    "de": ["geschaut", "gesehen", "süchtig", "fan", "fans"],
    "it": ["guardato", "appassionato", "fan", "fans"],
    "pt": ["assisti", "obcecado", "fã", "fãs"],
    "nl": ["gekeken", "gezien", "verslaafd", "fan", "fans"],
    "ru": ["смотрел", "досмотрел", "фанат"],
}

# Words that establish the *subject is a show* (English shorthand)
SHOW_WORDS = {
    "en": [r"\bshow\b", r"\bseries\b", r"\bseason\b", r"\bepisode\b",
           r"\bsaga\b", r"\bfilm\b", r"\bmovie\b", r"\bfilms\b", r"\bmovies\b"],
    "es": [r"\bserie\b", r"\bshow\b", r"\btemporada\b", r"\bcapítulo\b",
           r"\bpelícula\b", r"\bsaga\b"],
    "fr": [r"\bsérie\b", r"\bshow\b", r"\bsaison\b", r"\bépisode\b",
           r"\bfilm\b", r"\bsaga\b"],
    "de": [r"\bserie\b", r"\bstaffel\b", r"\bfolge\b", r"\bfilm\b"],
    "it": [r"\bserie\b", r"\bstagione\b", r"\bepisodio\b", r"\bfilm\b"],
    "pt": [r"\bsérie\b", r"\btemporada\b", r"\bepisódio\b", r"\bfilme\b"],
    "nl": [r"\bserie\b", r"\bseizoen\b", r"\baflevering\b", r"\bfilm\b"],
    "ru": [r"\bсериал\b", r"\bсезон\b", r"\bсерия\b"],
}

# CJK / Thai consumption — substring match, no boundary needed
CONSUMPTION_TERMS_CJK = {
    "ja": ["見た", "見て", "見終", "ファン", "ハマ", "推し"],
    "ko": ["봤", "보고", "다 봤", "팬", "덕질", "최애"],
    "zh": ["看完", "追剧", "粉丝", "迷弟", "迷妹"],
    "zh-Hant": ["看完", "追劇", "粉絲"],
    "th": ["ดูจบ", "ตามดู", "แฟน"],
    "id": ["menonton", "menyukai", "penggemar"],
    "vi": ["xem xong", "hâm mộ"],
    "ar": ["شاهدت", "معجب"],
}

# Visit terms — Latin script uses word-boundary regex; CJK uses substring.
VISIT_TERMS_LATIN = {
    "en": [r"\bvisited\b", r"\bvisiting\b", r"\bvisit to\b",
           r"\bwent to\b", r"\bgoing to\b", r"\bgo to\b",
           r"\bstood at\b", r"\bstood in\b", r"\bstood by\b",
           r"\bwalked through\b", r"\bwalked around\b", r"\bwalked along\b",
           r"\bstepped into\b", r"\bstepped onto\b",
           r"\barrived at\b", r"\barrived in\b",
           r"\bexplored\b", r"\bwandered\b", r"\bventured\b", r"\bstrolled\b",
           r"\bhiked\b", r"\bdrove\b", r"\bdriving\b",
           r"\bstopped at\b", r"\bstopped by\b", r"\bstopped in\b", r"\bstopped here\b",
           r"\bapproached\b", r"\broaming\b",
           r"\btrip to\b", r"\bjourney to\b", r"\btour\b", r"\btoured\b",
           r"\bon the tour\b", r"\bon location\b",
           r"\bsaw the\b",
           r"\bpilgrimage\b", r"\bset-jet\b",
           r"\bmade my way\b", r"\bmade our way\b",
           r"\bset foot\b"],
    "es": [r"\bvisit\w*", r"\bfui a\b", r"\bestuve en\b", r"\bcaminé\b",
           r"\bviaje a\b", r"\btour\b", r"\bperegrinaci"],
    "fr": [r"\bvisit\w*", r"\bsuis allé\b", r"\bj'étais\b", r"\bvoyage à\b",
           r"\bcircuit\b", r"\bpèlerinage\b"],
    "de": [r"\bbesucht\w*", r"\bging zu\b", r"\bwar in\b", r"\breise nach\b",
           r"\btour\b", r"\bpilger"],
    "it": [r"\bvisit\w*", r"\bandai\b", r"\bero a\b", r"\bviaggio a\b",
           r"\btour\b", r"\bpellegrinaggio\b"],
    "pt": [r"\bvisit\w*", r"\bfui a\b", r"\bestive em\b", r"\bviagem a\b",
           r"\btour\b", r"\bperegrina"],
    "nl": [r"\bbezocht\b", r"\bging naar\b", r"\bwas in\b", r"\breis naar\b",
           r"\bpelgrimstocht\b"],
    "ru": [r"посетил", "побывал", "поездка", "паломничество"],
}

VISIT_TERMS_CJK = {
    "ja": ["訪れた", "行った", "歩いた", "旅行", "ツアー", "巡礼", "聖地"],
    "ko": ["방문", "갔다", "걸었", "여행", "투어", "순례", "성지"],
    "zh": ["参观", "去了", "之旅", "朝圣", "取景地", "打卡"],
    "zh-Hant": ["參觀", "去了", "之旅", "朝聖", "取景地", "打卡"],
    "th": ["ไปเยือน", "ไปที่", "เดินทาง", "ทัวร์", "ตามรอย"],
    "id": ["mengunjungi", "pergi ke", "perjalanan"],
    "vi": ["thăm", "chuyến đi"],
    "ar": ["زرت", "ذهبت", "رحلة"],
}

# Bridge phrases — the *connective tissue* between consumption and visit
BRIDGE_PHRASES = {
    "en": [
        # Direct narrative-arc connectors
        "after i finished", "when the show ended", "after watching",
        "after i saw", "after i watched",
        # Compulsion / desire
        "i had to visit", "i had to see", "i had to go", "i had to come",
        "i knew i had to", "i just had to", "i needed to",
        "couldn't stop thinking", "couldn't get it out", "couldn't resist",
        # Identity / temporal markers
        "since the show", "ever since i", "post-series", "post show",
        "post-show", "since i first", "since i was",
        # Pilgrimage / set-jetting language
        "pilgrimage", "set-jet", "set jetter",
        # Emotional aftermath
        "missing the show", "still missed", "i missed", "obsession with",
        "obsessed with the show", "complete obsession",
        # Drawn / led / inspired
        "felt drawn", "drew me", "compelled me", "inspired me",
        "led me to", "led me there", "brought me to", "brought me here",
        "took me to", "took me there", "the show that took me",
        "introduced to", "introduced me to", "first introduced",
        "thanks to the show", "because of the show", "all because of",
        # Decision moments
        "had to make the trip", "decided to go", "decided to visit",
        "booked the trip", "made the trip", "planned a trip",
        # Dream-fulfilment
        "dream come true", "lifelong dream", "dream of mine",
        "finally got to", "finally visited", "at last",
        # Generic "fan made the trip"
        "as a fan", "being a fan", "fans like me", "fellow fans",
        "this fan's", "every fan",
    ],
    "es": ["después de terminar", "cuando la serie terminó", "tenía que visitar", "peregrinación", "después de ver", "no podía dejar de pensar", "tenía que ir", "decidí ir"],
    "fr": ["après avoir terminé", "quand la série s'est terminée", "je devais visiter", "pèlerinage", "je n'arrivais pas à", "il fallait que je", "j'ai décidé d'aller"],
    "de": ["nach dem ende", "als die serie", "ich musste einfach", "pilgerfahrt", "konnte nicht aufhören", "musste ich"],
    "it": ["dopo aver finito", "quando la serie è finita", "dovevo visitare", "pellegrinaggio", "non riuscivo a smettere", "dovevo andare"],
    "pt": ["depois de terminar", "quando a série acabou", "tinha que visitar", "peregrinação", "não conseguia parar", "decidi ir"],
    "nl": ["nadat ik klaar was", "toen de serie eindigde", "ik moest gewoon", "pelgrimstocht", "moest ik"],
    "ru": ["после того как закончил", "когда сериал закончился", "должен был посетить", "паломничество"],
    "ja": ["見終わって", "見終えて", "聖地巡礼", "ロケ地巡り", "ハマって", "行きたくて", "どうしても行きたかった"],
    "ko": ["다 보고", "성지순례", "촬영지", "꼭 가보고 싶어", "종영 후"],
    "zh": ["看完", "追完", "朝圣", "打卡", "一定要去", "决定去", "终于去"],
    "zh-Hant": ["看完", "追完", "朝聖", "打卡", "一定要去", "決定去", "終於去"],
    "th": ["ดูจบแล้ว", "ตามรอย", "ต้องไป", "ตัดสินใจไป"],
    "id": ["setelah menonton", "harus mengunjungi", "memutuskan untuk pergi"],
    "vi": ["sau khi xem xong", "phải đến thăm", "quyết định đi"],
    "ar": ["بعد أن انتهيت", "اضطررت لزيارة", "قررت الذهاب"],
}

# Series mentions per fandom.
# Each term is paired with a `whole_word` flag — True forces \b boundaries
# so e.g. "got" only matches as a standalone token, not inside "got back".
# For CJK / Thai scripts there are no word boundaries so we always substring-match.
FANDOM_TERMS = {
    "harry_potter": [
        ("harry potter", True), ("hogwarts", True), ("hogsmeade", True),
        ("wizarding world", True), ("warner bros studio tour", True),
        ("ハリーポッター", False), ("ホグワーツ", False),
        ("해리포터", False), ("호그와트", False),
        ("哈利波特", False), ("哈利·波特", False), ("霍格沃茨", False), ("霍格華茲", False),
        ("แฮร์รี่ พอตเตอร์", False), ("ฮอกวอตส์", False),
        ("гарри поттер", True),
    ],
    "game_of_thrones": [
        ("game of thrones", True), ("king's landing", True),
        ("winterfell", True), ("westeros", True), ("dubrovnik", True),
        ("juego de tronos", True), ("il trono di spade", True),
        ("ゲームオブスローンズ", False), ("왕좌의 게임", False),
        ("权力的游戏", False), ("權力的遊戲", False),
        ("เกมออฟโธรนส์", False),
        ("игра престолов", True),
    ],
    "breaking_bad": [
        ("breaking bad", True), ("walter white", True), ("heisenberg", True),
        ("los pollos", True), ("albuquerque", True), ("jesse pinkman", True),
        ("ブレイキングバッド", False),
        ("브레이킹 배드", False),
        ("绝命毒师", False), ("絕命毒師", False),
        ("เบรคกิ้งแบด", False),
        ("во все тяжкие", True),
    ],
    "sherlock": [
        ("sherlock", True), ("221b", True), ("baker street", True),
        ("シャーロック", False),
        ("셜록", False),
        ("神探夏洛克", False), ("新世紀福爾摩斯", False),
        ("เชอร์ล็อค", False),
        ("шерлок", True),
    ],
    "outlander": [
        ("outlander", True), ("jamie fraser", True), ("claire fraser", True),
        ("sassenach", True), ("lallybroch", True), ("dragonfly in amber", True),
        ("чужестранка", True),
        ("アウトランダー", False),
        ("아웃랜더", False),
        ("外乡人", False), ("古戰場傳奇", False),
        ("เอาท์แลนเดอร์", False),
    ],
    "lord_of_the_rings": [
        ("lord of the rings", True), ("lotr", True),
        ("middle earth", True), ("middle-earth", True),
        ("the shire", True), ("hobbiton", True), ("rivendell", True),
        ("frodo", True), ("gandalf", True), ("aragorn", True),
        ("herr der ringe", True), ("seigneur des anneaux", True),
        ("signore degli anelli", True), ("señor de los anillos", True),
        ("senhor dos anéis", True),
        ("властелин колец", True),
        ("ロード・オブ・ザ・リング", False), ("指輪物語", False),
        ("반지의 제왕", False),
        ("指环王", False), ("魔戒", False),
    ],
    "bridgerton": [
        ("bridgerton", True), ("lady whistledown", True),
        ("the bridgertons", True), ("anthony bridgerton", True),
        ("daphne bridgerton", True), ("simon basset", True),
        ("ブリジャートン", False),
        ("브리저튼", False),
        ("布里奇顿", False), ("柏捷頓", False),
        ("บริดเจอร์ตัน", False),
    ],
    "the_crown": [
        ("the crown netflix", True), ("the crown season", True),
        ("the crown series", True), ("the crown tv", True),
        ("the crown peter morgan", True),
        ("netflix the crown", True),
        ("クラウン netflix", False),
        ("더 크라운", False),
        ("王冠 netflix", False), ("王冠 netflix", False),
    ],
    "twilight": [
        ("twilight saga", True), ("edward cullen", True), ("bella swan", True),
        ("forks washington", True), ("la push", True),
        ("crepúsculo", True),
        ("сумерки", True),
        ("トワイライト", False),
        ("트와일라잇", False),
        ("暮光之城", False),
        ("ทไวไลท์", False),
    ],
    "money_heist": [
        ("money heist", True), ("la casa de papel", True),
        ("casa de papel", True), ("casa di carta", True),
        ("haus des geldes", True),
        ("el profesor", True),
        ("ペーパー・ハウス", False), ("紙の家", False),
        ("종이의 집", False),
        ("纸钞屋", False), ("紙房子", False),
    ],
    "your_name": [
        ("your name", True), ("kimi no na wa", True),
        ("mitsuha", True), ("taki", True), ("makoto shinkai", True),
        ("君の名は", False), ("君の名は。", False),
        ("너의 이름은", False),
        ("你的名字", False),
    ],
    "slam_dunk": [
        ("slam dunk", True), ("sakuragi", True), ("hanamichi", True),
        ("rukawa", True), ("shohoku", True),
        ("スラムダンク", False), ("スラム ダンク", False),
        ("슬램덩크", False), ("슬램 덩크", False),
        ("灌篮高手", False), ("灌籃高手", False),
        ("สแลมดังก์", False),
    ],
}


def _matches(text_low: str, terms: list[tuple[str, bool] | str]) -> bool:
    """Substring or \b…\b match depending on the term's `whole_word` flag."""
    for entry in terms:
        if isinstance(entry, tuple):
            term, whole_word = entry
        else:
            term, whole_word = entry, False
        if whole_word:
            # Latin-script: use word-boundary regex
            if re.search(r"\b" + re.escape(term.lower()) + r"\b", text_low):
                return True
        else:
            if term.lower() in text_low:
                return True
    return False

# ──────────────────────────────────────────────────────────────────────
# Anti-patterns: exclude these page types
# ──────────────────────────────────────────────────────────────────────

ANTI_FILMMAKER = [
    "the director said", "the showrunner", "the cinematographer", "the producer",
    "wrote the script", "we shot", "we filmed", "on set", "during production",
    "behind the camera", "the writer's room", "principal photography",
    "in an interview", "told us", "told the bbc", "told variety",
]

ANTI_COMMERCIAL = [
    "book now", "tickets here", "book your tour", "use my discount code",
    "buy tickets", "affiliate link", "sponsored by", "this post contains affiliate",
    "thanks to our sponsors", "this is a sponsored post", "powered by viator",
    "get exclusive access", "sign up today", "save 10%",
]

ANTI_RECAP = [
    "episode 1", "episode 2", "episode 3", "episode 4", "episode 5",
    "season finale", "in this episode", "this episode", "season 1 episode",
    "the writers chose", "the show's writers", "spoiler alert",
    "plot summary", "this scene", "this character",
]

# Practical-guide language — informational tourism content rather than narrative
ANTI_TRAVEL_GUIDE = [
    "ticket price", "opening hours", "how to book", "how to get there",
    "best time to visit", "we recommend", "i recommend", "must visit",
    "must-do", "must do", "must see", "must-see",
    "things to do", "top 10", "top ten", "top five", "top 5",
    "book in advance", "book your", "click here", "find out more",
    "more info", "for more info", "read more", "official website",
    "pro tip", "top tip", "useful tip", "handy tip",
    "ticket prices", "entry fee", "admission fee",
    "travel guide", "complete guide", "ultimate guide", "guide to",
    "step-by-step", "step by step",
]

# Domains that are review/listing/booking platforms, never narrative essays.
# Match by suffix; we strip any leading "www." in the caller.
BLOCKED_DOMAINS = {
    "trip.com", "tripadvisor.com", "tripadvisor.co.uk",
    "senscritique.com", "douxreviews.com", "imdb.com",
    "rottentomatoes.com", "metacritic.com",
    "expedia.com", "booking.com", "hotels.com", "viator.com",
    "getyourguide.com", "kayak.com",
    "yelp.com", "tripsavvy.com",
}


# Review / listing language — TV-review and rating sites
ANTI_REVIEW_SITE = [
    r"\b\d+\.?\d*\s*/\s*10\b",          # "8/10", "9.5/10"
    r"\b\d+\.?\d*\s*out of\s*10\b",     # "8 out of 10"
    r"\b\d+\.?\d*\s*stars?\b",          # "5 stars", "4.5 star"
    r"\brated\s+\d",                     # "rated 8"
    r"\brating[:\s]+\d",                 # "rating: 8"
    r"\bbest\s+episode\b",
    r"\bworst\s+episode\b",
    r"\bcurrently\s+watching\b",
    r"\bjust\s+finished\s+season\b",
    r"\bnow\s+streaming\b",
    r"\bfirst\s+broadcast\s+date\b",
    r"\bseries\s+created\b",
    r"\bdirected\s+by\b",
    r"\bcreated\s+by\b",
    r"\bstars\s+\w+\s+\w+\s+as\b",       # "stars John Smith as ..."
]

# YouTube-specific anti-patterns — match genres that look like vlogs but
# aren't first-person travel narratives. Substring match (case-insensitive
# applied by caller).  These are applied additively in stage 4.

ANTI_YT_REACTION = [
    # "Reaction" / "first-time-watcher" genre — viewer commentary, not travel.
    "first time watching", "first time reacting", "first reaction",
    "reacting to", "my reaction", "my reaction to", "reaction video",
    "blind reaction", "blind watch",
    "초보 리액션", "リアクション動画", "初見反応",
]

ANTI_YT_PROMO = [
    # Sponsored / promo / affiliate language seen in YT descriptions and
    # in-video reads.
    "today's video is sponsored", "this video is sponsored", "thanks to my sponsor",
    "thanks to our sponsor", "sponsored by", "use code", "use my code",
    "promo code", "discount code", "affiliate link", "link in the description",
    "link in the bio", "check the description", "in the description below",
    "use my discount", "save with code", "get 10% off", "get 20% off",
]

ANTI_YT_VLOG_NOISE = [
    # Channel-housekeeping language — present in vlogs but signals the
    # content is mostly meta-channel rather than travel narrative.
    "smash that like button", "smash the like button",
    "hit the like button", "hit the bell", "ring the bell", "bell icon",
    "subscribe to my channel", "subscribe to the channel",
    "don't forget to subscribe", "make sure to subscribe",
    "leave a comment", "let me know in the comments", "in the comments below",
    "what do you think in the comments", "thanks for watching",
    "see you in the next video", "see you next time",
    "channel membership", "join my channel", "patreon",
]

ANTI_YT_THEMEPARK_REVIEW = [
    # Rides-and-queues language — common in Universal / theme-park "vlogs"
    # which review rides rather than narrate a fan pilgrimage.
    "queue time", "wait time was", "fast pass", "lightning lane",
    "express pass", "the queue line",
    "the ride starts", "the ride begins", "the ride was",
    "we rode the", "i rode the",
    "let's check out the ride", "first ride of the day",
    "this ride is amazing", "this ride has",
    "the line was", "the line moved", "the line went",
    "the ride is themed", "this attraction",
]

# ──────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────


def detect_lang_safe(text: str) -> str:
    try:
        return detect_language(text[:3000])
    except LangDetectException:
        return "en"


def _count_matches(text: str, patterns: Iterable[str]) -> int:
    """Count how many distinct patterns from `patterns` appear in `text`."""
    hits = 0
    for p in patterns:
        if p.startswith("\\b") or "\\" in p:
            if re.search(p, text):
                hits += 1
        else:
            if p in text:
                hits += 1
    return hits


def _consumption_signal_present(text_low: str, language: str) -> bool:
    """
    A consumption signal requires either:
      (a) Latin-script: a CONSUMPTION token AND a SHOW word in the same sentence
      (b) CJK / non-Latin: a substring CJK consumption marker anywhere
    """
    # CJK / Thai etc.
    cjk_terms = CONSUMPTION_TERMS_CJK.get(language, [])
    if any(t in text_low for t in cjk_terms):
        return True

    # Latin-script: sentence-level co-occurrence with a show word
    cons_tokens = CONSUMPTION_TERMS_STRICT.get(language)
    show_patterns = SHOW_WORDS.get(language)
    if not cons_tokens or not show_patterns:
        # Fall back to English (for mixed-language essays)
        cons_tokens = CONSUMPTION_TERMS_STRICT["en"]
        show_patterns = SHOW_WORDS["en"]

    sentences = re.split(r"(?<=[.!?。！？])\s+", text_low)
    for s in sentences:
        cons_hit = any(re.search(r"\b" + re.escape(t) + r"\b", s) for t in cons_tokens)
        show_hit = any(re.search(p, s) for p in show_patterns)
        if cons_hit and show_hit:
            return True
    return False


def _visit_signal_present(text_low: str, language: str) -> bool:
    cjk_terms = VISIT_TERMS_CJK.get(language, [])
    if any(t in text_low for t in cjk_terms):
        return True
    patterns = VISIT_TERMS_LATIN.get(language, VISIT_TERMS_LATIN["en"])
    return any(re.search(p, text_low) for p in patterns)


def _visit_in_window(window_low: str, language: str) -> bool:
    cjk_terms = VISIT_TERMS_CJK.get(language, [])
    if any(t in window_low for t in cjk_terms):
        return True
    patterns = VISIT_TERMS_LATIN.get(language, VISIT_TERMS_LATIN["en"])
    return any(re.search(p, window_low) for p in patterns)


def _first_person_ratio(text: str, language: str) -> float:
    """Approximate share of tokens that are first-person markers."""
    text_lower = text.lower()
    tokens = max(len(text.split()), 1)
    markers = FIRST_PERSON.get(language, FIRST_PERSON["en"])
    fp_hits = 0
    for m in markers:
        if m.startswith("\\b"):
            fp_hits += len(re.findall(m, text_lower))
        else:
            fp_hits += text_lower.count(m.lower())
    return fp_hits / tokens


def _segment_into_windows(text: str, words_per_window: int = 200) -> list[str]:
    """Slide a window across the text for co-occurrence checking."""
    words = text.split()
    if len(words) <= words_per_window:
        return [text]
    windows = []
    step = words_per_window // 2
    for i in range(0, len(words) - words_per_window + 1, step):
        windows.append(" ".join(words[i : i + words_per_window]))
    return windows


def _term_positions(text_low: str, terms: list[tuple[str, bool] | str]) -> list[int]:
    """Character-offset positions where any term in `terms` appears."""
    positions: list[int] = []
    for entry in terms:
        if isinstance(entry, tuple):
            term, whole_word = entry
        else:
            term, whole_word = entry, False
        if whole_word:
            for m in re.finditer(r"\b" + re.escape(term.lower()) + r"\b", text_low):
                positions.append(m.start())
        else:
            i = 0
            t_low = term.lower()
            while True:
                j = text_low.find(t_low, i)
                if j < 0:
                    break
                positions.append(j)
                i = j + 1
    return sorted(positions)


def _regex_positions(text_low: str, patterns: list[str]) -> list[int]:
    positions: list[int] = []
    for p in patterns:
        for m in re.finditer(p, text_low):
            positions.append(m.start())
    return sorted(positions)


def _fp_positions(text_low: str, language: str) -> list[int]:
    markers = FIRST_PERSON.get(language, FIRST_PERSON["en"])
    positions: list[int] = []
    for m in markers:
        if m.startswith(r"\b") or "\\" in m:
            for mt in re.finditer(m, text_low):
                positions.append(mt.start())
        else:
            i = 0
            t_low = m.lower()
            while True:
                j = text_low.find(t_low, i)
                if j < 0:
                    break
                positions.append(j)
                i = j + 1
    return sorted(positions)


def _visit_positions(text_low: str, language: str) -> list[int]:
    positions = _term_positions(text_low, VISIT_TERMS_CJK.get(language, []))
    positions += _regex_positions(text_low, VISIT_TERMS_LATIN.get(language, VISIT_TERMS_LATIN["en"]))
    return sorted(positions)


def _close_pair_exists(positions_a: list[int], positions_b: list[int], max_chars: int) -> bool:
    """Whether any pair (a, b) has |a - b| ≤ max_chars. Linear scan with two pointers."""
    if not positions_a or not positions_b:
        return False
    i = j = 0
    while i < len(positions_a) and j < len(positions_b):
        if abs(positions_a[i] - positions_b[j]) <= max_chars:
            return True
        if positions_a[i] < positions_b[j]:
            i += 1
        else:
            j += 1
    return False


def _fandom_density(text_low: str, fandom_key: str) -> int:
    """Total count of fandom-term occurrences for this fandom."""
    if fandom_key not in FANDOM_TERMS:
        return 0
    total = 0
    for entry in FANDOM_TERMS[fandom_key]:
        if isinstance(entry, tuple):
            term, whole_word = entry
        else:
            term, whole_word = entry, False
        if whole_word:
            total += len(re.findall(r"\b" + re.escape(term.lower()) + r"\b", text_low))
        else:
            total += text_low.count(term.lower())
    return total


# ──────────────────────────────────────────────────────────────────────
# Fan-tourism destinations per fandom — actual real-world places visited
# ──────────────────────────────────────────────────────────────────────

# Real-world locations only — used by the strict place-visit-window gate.
# Ambiguous in-universe names (e.g. "Hogwarts", "King's Landing", "Baker Street")
# are EXCLUDED here because they can be referenced in plot/fan-discussion without
# any real-world visit. Names that contain visit-verb tokens (e.g. "studio tour")
# are also avoided — they'd auto-trip the visit-verb regex on themselves.
FAN_PLACES = {
    "harry_potter": [
        # Studios / theme parks (full disambiguated names)
        "warner bros studio tour london", "warner bros. studio tour",
        "the making of harry potter", "wizarding world of harry potter",
        "universal studios", "universal orlando", "universal japan",
        "universal hollywood", "harry potter world",
        "leavesden", "watford",
        # UK filming locations (real-world geography)
        "alnwick castle", "alnwick", "lacock abbey", "lacock",
        "christ church", "bodleian", "durham cathedral", "durham",
        "glenfinnan viaduct", "glenfinnan", "glencoe", "goathland",
        "loch shiel", "loch eilt", "elephant house",
        "platform 9 3/4", "platform nine and three quarters",
        "king's cross station", "kings cross station",
    ],
    "game_of_thrones": [
        # Croatia
        "dubrovnik", "split", "trsteno", "klis", "lokrum",
        # Northern Ireland
        "belfast", "northern ireland", "ballintoy", "castle ward", "cushendun",
        "magheramorne", "dark hedges", "tollymore",
        # Iceland / Spain / Morocco / Malta
        "iceland", "vatnajokull", "vík", "kirkjufell",
        "girona", "seville", "alcázar", "alcazar", "essaouira", "ait ben haddou",
        "mdina", "valletta",
    ],
    "breaking_bad": [
        "albuquerque", "new mexico",
        "walter white's house", "walter whites house", "white's house",
        "los pollos hermanos", "los pollos", "twisters", "java joe's", "java joes",
        "the candy lady", "candy lady", "to'hajiilee", "tohajiilee",
        "tinkertown",
        "garduño's", "gardunos", "loyola's", "loyolas",
    ],
    "sherlock": [
        "north gower street", "north gower",
        "sherlock holmes museum", "speedy's cafe", "speedy's sandwich",
        "speedy's", "speedys", "bart's hospital", "st bart's", "saint barts",
        "leinster gardens",
    ],
    "outlander": [
        # Scotland filming locations
        "doune castle", "midhope castle", "blackness castle", "hopetoun house",
        "preston mill", "aberdour castle", "drummond castle",
        "linlithgow palace", "glasgow university", "glasgow cathedral",
        "culloden battlefield", "culloden moor", "clava cairns",
        "glen coe", "glencoe", "highland folk museum",
        "kinloch rannoch", "fort william", "the cairngorms",
        "falkland", "falkland village",
        # Themed tours
        "outlander tour", "outlander tours",
    ],
    "lord_of_the_rings": [
        # New Zealand filming locations
        "hobbiton", "matamata", "the shire movie set",
        "mount doom", "mount ngauruhoe", "tongariro national park",
        "tongariro alpine crossing",
        "mount sunday", "edoras film location",
        "queenstown", "glenorchy", "paradise valley",
        "fiordland", "milford sound", "te anau",
        "weta workshop", "weta cave",
        "putangirua pinnacles", "kaitoke regional park",
    ],
    "bridgerton": [
        "bath uk", "city of bath",
        "royal crescent", "no 1 royal crescent",
        "holburne museum", "bath assembly rooms",
        "ranger's house", "rangers house", "greenwich ranger's house",
        "hatfield house", "syon house", "ham house",
        "wilton house",
        "regency town house",
        "halton house",
    ],
    "the_crown": [
        "lancaster house", "wilton house",
        "belvoir castle", "winchester cathedral",
        "ely cathedral", "burghley house",
        "elveden hall", "knebworth house",
        "somerleyton hall", "ardverikie estate",
        "harewood house",
    ],
    "twilight": [
        "forks washington", "forks wa",
        "la push beach", "first beach la push",
        "rialto beach", "ruby beach",
        "port angeles",
        "vancouver film locations",
        "kalama",
        "oxbow regional park",
        "st helens oregon",
        "carver oregon",
        "view ridge park",
    ],
    "money_heist": [
        "real casa de la moneda", "real fábrica de moneda",
        "fábrica nacional de moneda y timbre",
        "palacio real de madrid", "royal palace of madrid",
        "banco de españa",
        "consejo superior de investigaciones científicas",
        "csic madrid",
        "panticosa", "tarazona", "torrelaguna",
    ],
    "your_name": [
        "hida furukawa", "hida city", "hida gifu",
        "gifu prefecture",
        "suga shrine", "suga jinja", "yotsuya suga",
        "yotsuya station", "shinanomachi",
        "tokyo metropolitan government building",
        "shinjuku ncf", "national art center tokyo",
        "lake suwa", "itomori",
        "iida city",
    ],
    "slam_dunk": [
        "kamakura high school", "kamakurakōkō-mae",
        "kamakurakokomae station", "kamakura koko mae",
        "enoshima electric railway", "enoden",
        "shichirigahama", "kamakura crossing",
        "shonan", "shonan beach",
        "kamakura", "enoshima",
    ],
}


def _fan_place_mentions(text_low: str, fandom_key: str) -> tuple[int, int]:
    """Return (distinct_places, total_mentions) for the fandom."""
    places = FAN_PLACES.get(fandom_key, [])
    distinct = 0
    total = 0
    for pl in places:
        n = text_low.count(pl)
        if n > 0:
            distinct += 1
            total += n
    return distinct, total


def _fan_place_positions(text_low: str, fandom_key: str) -> list[int]:
    """Char-offsets of fan-place mentions."""
    positions: list[int] = []
    for pl in FAN_PLACES.get(fandom_key, []):
        i = 0
        while True:
            j = text_low.find(pl, i)
            if j < 0:
                break
            positions.append(j)
            i = j + 1
    return sorted(positions)


def _window_has_first_person(window: str, language: str) -> bool:
    fp_markers = FIRST_PERSON.get(language, FIRST_PERSON["en"])
    for m in fp_markers:
        if m.startswith(r"\b") or "\\" in m:
            if re.search(m, window):
                return True
        elif m.lower() in window:
            return True
    return False


def _has_triple_window(text_low: str, fandom_key: str, language: str,
                       window_size: int, min_windows: int) -> tuple[int, int]:
    """
    Slide windows over text. Count windows that contain ALL THREE:
      (i) a fandom term, (ii) a visit term, (iii) a first-person pronoun.
    """
    pool = FANDOM_TERMS.get(fandom_key, [])
    count = 0
    windows = _segment_into_windows(text_low, words_per_window=window_size)
    for w in windows:
        if not _matches(w, pool):
            continue
        if not _visit_in_window(w, language):
            continue
        if _window_has_first_person(w, language):
            count += 1
            if count >= min_windows:
                return count, len(windows)
    return count, len(windows)


def _has_place_visit_window(text_low: str, fandom_key: str, language: str,
                            window_size: int, min_windows: int) -> tuple[int, int]:
    """
    Slide windows over text. Count windows containing:
      (i) a FAN-PLACE name (real-world filming/themed-park location for this fandom),
      (ii) a visit verb,
      (iii) a first-person pronoun.
    This is the gold-standard fan-tourism signal — the writer literally describes
    going to a specific fan location.
    """
    places = FAN_PLACES.get(fandom_key, [])
    if not places:
        return 0, 0
    count = 0
    windows = _segment_into_windows(text_low, words_per_window=window_size)
    for w in windows:
        if not any(pl in w for pl in places):
            continue
        if not _visit_in_window(w, language):
            continue
        if _window_has_first_person(w, language):
            count += 1
            if count >= min_windows:
                return count, len(windows)
    return count, len(windows)


# ──────────────────────────────────────────────────────────────────────
# The four filtering stages
# ──────────────────────────────────────────────────────────────────────


def stage1_length_and_form(text: str, language: str, cfg: dict) -> tuple[bool, str]:
    """Length, paragraphs, first-person density."""
    word_count = len(text.split())
    if word_count < cfg.get("min_word_count", 600):
        return False, f"too_short:{word_count}w"
    if word_count > cfg.get("max_word_count", 12000):
        return False, f"too_long:{word_count}w"

    paragraphs = [p for p in re.split(r"\n+", text) if len(p.strip().split()) >= 10]
    if len(paragraphs) < cfg.get("min_paragraphs", 6):
        return False, f"too_few_paragraphs:{len(paragraphs)}"

    fp_ratio = _first_person_ratio(text, language)
    if fp_ratio < cfg.get("min_first_person_ratio", 0.020):
        return False, f"low_first_person:{fp_ratio:.4f}"

    return True, "ok"


def detect_fandom_from_text(text_low: str) -> str | None:
    """Identify the fandom by counting term hits across all fandoms."""
    scores: dict[str, int] = {}
    for fandom_key, terms in FANDOM_TERMS.items():
        hits = 0
        for entry in terms:
            if isinstance(entry, tuple):
                term, whole_word = entry
            else:
                term, whole_word = entry, False
            if whole_word:
                hits += len(re.findall(r"\b" + re.escape(term.lower()) + r"\b", text_low))
            else:
                hits += text_low.count(term.lower())
        if hits:
            scores[fandom_key] = hits
    if not scores:
        return None
    return max(scores.items(), key=lambda kv: kv[1])[0]


def stage2_cooccurrence(text: str, fandom: str | None, language: str, cfg: dict) -> tuple[bool, str, str | None]:
    """
    Tightened narrative-arc test (v2.3, audit-driven). The chosen fandom must satisfy:

      (a) Consumption-+-show signal present anywhere — the writer is a fan
      (b) Fandom-term DENSITY ≥ min_fandom_mentions (default 5)
      (c) **Place-visit windows** — ≥ min_place_visit_windows windows (default 2)
          containing all three of {a real-world fan-tourism place name,
          a visit verb, a first-person pronoun}. This is the gold-standard
          fan-tourism signal — the writer literally describes going TO a
          specific fan location.

          This will exclude fan-fiction discussions, fan-gossip threads,
          cultural commentary, and film-reviews even when those have plenty
          of fandom mentions, first-person voice and generic "went" verbs.

    Returns (ok, reason, detected_fandom).
    """
    text_low = text.lower()
    window_size = cfg.get("cooccurrence_window", 80)
    min_density = cfg.get("min_fandom_mentions", 5)
    min_place_visit_windows = cfg.get("min_place_visit_windows", 2)

    # (a) Consumption + show
    if not _consumption_signal_present(text_low, language):
        return False, "no_consumption_signal", None

    # (b)+(c) — chosen fandom must satisfy density AND ≥2 place-visit-fp windows
    candidates: list[str] = []
    if fandom and fandom in FANDOM_TERMS:
        candidates.append(fandom)
    candidates.extend(k for k in FANDOM_TERMS if k not in candidates)

    best_fandom: str | None = None
    best_score: tuple[int, int] = (0, 0)
    failure_summary: list[str] = []

    for fk in candidates:
        density = _fandom_density(text_low, fk)
        if density < min_density:
            failure_summary.append(f"{fk}:dens={density}")
            continue

        pv_count, _ = _has_place_visit_window(text_low, fk, language, window_size, min_place_visit_windows)
        if pv_count < min_place_visit_windows:
            failure_summary.append(f"{fk}:pv={pv_count}")
            continue

        score = (pv_count, density)
        if score > best_score:
            best_score = score
            best_fandom = fk

    if best_fandom is None:
        # Differentiate "no fandom at all reaches density" vs "had density but no place-visit"
        if all(":dens=" in s for s in failure_summary):
            return False, f"low_fandom_density:<{min_density}", None
        return False, f"no_place_visit_window:<{min_place_visit_windows}", None

    return True, "ok", best_fandom


# Explicit fan-tourism markers — multilingual.
# If a long, first-person essay with consumption signals also contains one of
# these tour-vocabulary tokens, treat as a valid narrative even if no classic
# bridge phrase appears (reverse-narrative essays often skip the bridge).
TOURISM_MARKERS = {
    "en": ["filming location", "filming site", "shooting location",
           "shot on location", "where they filmed", "where it was filmed",
           "behind the scenes", "the show's set", "set tour", "studio tour",
           "themed tour", "world tour of", "fan tour", "diary of a"],
    "es": ["lugares de rodaje", "set de filmación", "tour temático"],
    "fr": ["lieux de tournage", "site de tournage", "visite des décors"],
    "de": ["drehorte", "drehort", "studio tour"],
    "it": ["luoghi di ripresa", "set cinematografici"],
    "pt": ["locais de filmagem", "locações"],
    "ja": ["ロケ地", "撮影地", "撮影スポット"],
    "ko": ["촬영지", "촬영 장소"],
    "zh": ["取景地", "拍摄地", "外景地"],
    "zh-Hant": ["取景地", "拍攝地"],
    "th": ["สถานที่ถ่ายทำ", "โลเคชั่น"],
}


def stage3_bridge_phrase(text: str, language: str, cfg: dict) -> tuple[bool, str]:
    """
    Accept if ANY of:
      - a native-language bridge phrase is present
      - the English bridge list matches (cross-language fallback)
      - an explicit fan-tourism marker appears within `marker_fp_proximity_chars`
        characters of a first-person pronoun (so listing/review pages whose
        marker is detached from narrative voice are rejected)
    """
    if not cfg.get("require_bridge_phrase", True):
        return True, "skipped"

    text_low = text.lower()
    bridges = BRIDGE_PHRASES.get(language, [])
    if any(b.lower() in text_low for b in bridges):
        return True, "ok"
    if any(b.lower() in text_low for b in BRIDGE_PHRASES["en"]):
        return True, "ok_via_en"

    marker_prox = cfg.get("marker_fp_proximity_chars", 320)
    markers = TOURISM_MARKERS.get(language, []) + TOURISM_MARKERS["en"]
    marker_positions: list[int] = []
    for m in markers:
        i = 0
        m_low = m.lower()
        while True:
            j = text_low.find(m_low, i)
            if j < 0:
                break
            marker_positions.append(j)
            i = j + 1
    marker_positions.sort()
    if not marker_positions:
        return False, "no_bridge_phrase"

    fp_pos = _fp_positions(text_low, language)
    if _close_pair_exists(marker_positions, fp_pos, marker_prox):
        return True, "ok_via_tourism_marker"

    return False, "marker_not_near_first_person"


def stage4_anti_patterns(text: str, cfg: dict, text_en: str | None = None,
                          domain: str | None = None) -> tuple[bool, str]:
    """Exclude filmmaker, commercial, plot-recap, travel-guide and review-site pages.

    Checks both the original-language text and the English-translated text
    (when provided) so non-English posts can't slip through by translating
    'must-visit' into Thai. Also blocks known listing/review/booking domains.
    """
    if not cfg.get("apply_anti_patterns", True):
        return True, "skipped"

    # Domain blocklist
    if domain:
        d = domain.lower().removeprefix("www.")
        for blocked in BLOCKED_DOMAINS:
            if d == blocked or d.endswith("." + blocked):
                return False, f"blocked_domain:{d}"

    # Check both native and translated text; take the worst case
    sources = [text.lower()]
    if text_en and text_en != text:
        sources.append(text_en.lower())

    def hits(patterns):
        return max(_count_matches(s, patterns) for s in sources)

    fm_hits = hits(ANTI_FILMMAKER)
    if fm_hits >= 3:
        return False, f"filmmaker_voice:{fm_hits}"

    com_hits = hits(ANTI_COMMERCIAL)
    if com_hits >= 2:
        return False, f"commercial:{com_hits}"

    recap_hits = hits(ANTI_RECAP)
    if recap_hits >= 4:
        return False, f"plot_recap:{recap_hits}"

    guide_hits = hits(ANTI_TRAVEL_GUIDE)
    if guide_hits >= cfg.get("max_travel_guide_hits", 3):
        return False, f"travel_guide:{guide_hits}"

    review_hits = hits(ANTI_REVIEW_SITE)
    if review_hits >= cfg.get("max_review_site_hits", 3):
        return False, f"review_site:{review_hits}"

    # YouTube-specific anti-patterns — only meaningful for transcripts but
    # cheap to evaluate everywhere. Thresholds are tighter than the blog
    # equivalents because a single "first time watching" or two "sponsored"
    # mentions are very strong genre signals.
    yt_react_hits = hits(ANTI_YT_REACTION)
    if yt_react_hits >= cfg.get("max_yt_reaction_hits", 1):
        return False, f"yt_reaction:{yt_react_hits}"

    yt_promo_hits = hits(ANTI_YT_PROMO)
    if yt_promo_hits >= cfg.get("max_yt_promo_hits", 2):
        return False, f"yt_promo:{yt_promo_hits}"

    yt_noise_hits = hits(ANTI_YT_VLOG_NOISE)
    if yt_noise_hits >= cfg.get("max_yt_vlog_noise_hits", 4):
        return False, f"yt_vlog_noise:{yt_noise_hits}"

    yt_themepark_hits = hits(ANTI_YT_THEMEPARK_REVIEW)
    if yt_themepark_hits >= cfg.get("max_yt_themepark_hits", 5):
        return False, f"yt_themepark_review:{yt_themepark_hits}"

    return True, "ok"


# ──────────────────────────────────────────────────────────────────────
# Main entry point
# ──────────────────────────────────────────────────────────────────────


def evaluate(article: dict, fandom_hint: str | None, cfg: dict) -> dict:
    """
    Evaluate a candidate article against the four stages.

    Returns a dict augmenting `article` with:
      - accepted (bool)
      - reject_reason (str)
      - language
      - word_count
      - first_person_ratio
      - stage_verdicts (per-stage)
    """
    text = article.get("text", "")
    if not text:
        return {**article, "accepted": False, "reject_reason": "empty_text", "stage_verdicts": {}}

    lang = detect_lang_safe(text)
    article["language"] = lang
    article["word_count"] = len(text.split())
    article["first_person_ratio"] = _first_person_ratio(text, lang)

    verdicts = {}

    ok, reason = stage1_length_and_form(text, lang, cfg)
    verdicts["stage1_length"] = reason
    if not ok:
        return {**article, "accepted": False, "reject_reason": reason, "stage_verdicts": verdicts}

    ok, reason, detected_fandom = stage2_cooccurrence(text, fandom_hint, lang, cfg)
    verdicts["stage2_cooccurrence"] = reason
    article["detected_fandom"] = detected_fandom
    if not ok:
        return {**article, "accepted": False, "reject_reason": reason, "stage_verdicts": verdicts}

    ok, reason = stage3_bridge_phrase(text, lang, cfg)
    verdicts["stage3_bridge"] = reason
    if not ok:
        return {**article, "accepted": False, "reject_reason": reason, "stage_verdicts": verdicts}

    text_en = article.get("text_en")
    ok, reason = stage4_anti_patterns(text, cfg, text_en=text_en, domain=article.get("domain"))
    verdicts["stage4_anti_patterns"] = reason
    if not ok:
        return {**article, "accepted": False, "reject_reason": reason, "stage_verdicts": verdicts}

    return {**article, "accepted": True, "reject_reason": None, "stage_verdicts": verdicts}
