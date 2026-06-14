"""Re-translate non-English posts using Google Translate (free, via deep-translator).

Reads the translation audit CSV to identify bad/rough posts, pulls original text
from the merged corpus, translates paragraph-by-paragraph (respecting the 5000-char
limit), and writes override records to posts_retranslated_override.jsonl.

Usage:
    python retranslate_google.py                      # bad only
    python retranslate_google.py --include-rough       # bad + rough
    python retranslate_google.py --all-non-english     # every non-EN post
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
import time
from pathlib import Path

from deep_translator import GoogleTranslator

logger = logging.getLogger("retranslate_google")

LANG_MAP = {
    "ko": "ko", "ja": "ja", "zh": "zh-CN", "zh-Hant": "zh-TW",
    "th": "th", "id": "id", "vi": "vi", "fr": "fr", "de": "de",
    "es": "es", "pt": "pt", "ru": "ru", "it": "it", "ar": "ar",
}
CHUNK_LIMIT = 1500  # URL-encoded CJK triples in size; keep well under ~8K URL limit


def translate_long(text: str, src_lang: str, delay: float = 0.5) -> str:
    src = LANG_MAP.get(src_lang, "auto")
    translator = GoogleTranslator(source=src, target="en")

    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    chunks: list[str] = []
    buf = ""
    for p in paragraphs:
        if len(buf) + len(p) + 2 <= CHUNK_LIMIT:
            buf = (buf + "\n\n" + p) if buf else p
        else:
            if buf:
                chunks.append(buf)
            if len(p) > CHUNK_LIMIT:
                for i in range(0, len(p), CHUNK_LIMIT):
                    chunks.append(p[i:i + CHUNK_LIMIT])
                buf = ""
            else:
                buf = p
    if buf:
        chunks.append(buf)

    translated: list[str] = []
    for i, chunk in enumerate(chunks):
        try:
            result = translator.translate(chunk)
            translated.append(result or "")
        except Exception as exc:
            logger.warning("Chunk %d/%d failed: %s", i + 1, len(chunks), exc)
            translated.append("")
        if delay and i < len(chunks) - 1:
            time.sleep(delay)

    return "\n\n".join(translated)


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text("utf-8").splitlines() if l.strip()]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit", default="output/reports/translation_audit.csv")
    parser.add_argument("--corpus", default="output/accepted/posts_merged_translated.jsonl")
    parser.add_argument("--output", default="output/accepted/posts_retranslated_override.jsonl")
    parser.add_argument("--include-rough", action="store_true",
                        help="Also re-translate 'rough' posts.")
    parser.add_argument("--all-non-english", action="store_true",
                        help="Re-translate every non-English post regardless of verdict.")
    parser.add_argument("--delay", type=float, default=0.8,
                        help="Seconds between Google Translate calls (politeness).")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stderr)],
    )

    corpus = {p["url"]: p for p in load_jsonl(Path(args.corpus))}

    # Determine which URLs to redo
    if args.all_non_english:
        targets = {url for url, p in corpus.items() if p.get("language", "en") != "en"}
        logger.info("All non-English: %d posts", len(targets))
    else:
        want = {"bad"} | ({"rough"} if args.include_rough else set())
        targets = set()
        with open(args.audit) as f:
            for row in csv.DictReader(f):
                if row["verdict"] in want:
                    targets.add(row["url"])
        logger.info("Flagged for re-translation: %d (verdicts=%s)", len(targets), sorted(want))

    out_path = Path(args.output)
    done: set[str] = set()
    if args.resume and out_path.exists():
        for r in load_jsonl(out_path):
            done.add(r["url"])
        logger.info("Resume: %d already done", len(done))

    todo = [u for u in targets if u in corpus and u not in done]
    logger.info("Re-translating %d posts", len(todo))
    if not todo:
        logger.info("Nothing to do.")
        return

    out_path.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if args.resume else "w"
    with open(out_path, mode, encoding="utf-8") as f:
        for i, url in enumerate(todo, 1):
            p = corpus[url]
            lang = p.get("language", "en")
            wc = p.get("word_count") or len(p.get("text", "").split())
            logger.info("[%d/%d] %s [%s] %dw", i, len(todo), url[:70], lang, wc)
            try:
                en = translate_long(p.get("text", ""), lang, delay=args.delay)
            except Exception as exc:
                logger.warning("Failed on %s: %s", url, exc)
                continue
            f.write(json.dumps({
                "url": url,
                "language": lang,
                "text_en": en,
                "translated": True,
                "retranslated_with": "google_translate",
            }, ensure_ascii=False) + "\n")
            f.flush()
            logger.info("  → %d words translated", len(en.split()))

    logger.info("Wrote overrides → %s", out_path)


if __name__ == "__main__":
    main()
