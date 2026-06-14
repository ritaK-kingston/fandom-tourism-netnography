"""Re-translate the non-English posts flagged as degenerate/hallucinated.

Reads output/reports/translation_audit.csv (verdict ∈ {bad, rough}), pulls the
original-language `text` from the merged corpus, and re-translates with
NLLB-3.3B using a hardened preprocessing + aggressive anti-loop decode config.

Writes an *override* file keyed by URL:
    output/accepted/posts_retranslated_override.jsonl
which merge_corpus.py applies last (highest priority) so the better English
replaces the degenerate text_en without disturbing the per-source files.

This is the best no-API-key option. A later DeepL / LLM pass can target
whatever still fails the re-audit.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path

from translate_corpus import NllbTranslator

logger = logging.getLogger("retranslate_flagged")


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit", default="output/reports/translation_audit.csv")
    parser.add_argument("--corpus", default="output/accepted/posts_merged_translated.jsonl")
    parser.add_argument("--output", default="output/accepted/posts_retranslated_override.jsonl")
    parser.add_argument("--model", default="facebook/nllb-200-3.3B")
    parser.add_argument("--include-rough", action="store_true",
                        help="Also re-translate 'rough' posts, not just 'bad'.")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stderr)],
    )

    # Which URLs to redo?
    want = {"bad"} | ({"rough"} if args.include_rough else set())
    targets: set[str] = set()
    with open(args.audit) as f:
        for row in csv.DictReader(f):
            if row["verdict"] in want:
                targets.add(row["url"])
    logger.info("Flagged for re-translation: %d (verdicts=%s)", len(targets), sorted(want))

    corpus = {p["url"]: p for p in load_jsonl(Path(args.corpus))}

    out_path = Path(args.output)
    done: set[str] = set()
    if args.resume and out_path.exists():
        for r in load_jsonl(out_path):
            done.add(r["url"])
        logger.info("Resume: %d already overridden", len(done))

    todo = [u for u in targets if u in corpus and u not in done]
    logger.info("Re-translating %d posts", len(todo))
    if not todo:
        logger.info("Nothing to do."); return

    # Aggressive anti-loop decode: block any repeated trigram, strong penalty,
    # and cap output length to ~1.4× the source token count.
    translator = NllbTranslator(
        model_name=args.model,
        no_repeat_ngram_size=3,
        repetition_penalty=1.5,
        num_beams=4,
        max_new_tokens_factor=1.4,
    )

    mode = "a" if args.resume else "w"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, mode, encoding="utf-8") as f:
        for i, url in enumerate(todo, 1):
            p = corpus[url]
            lang = p.get("language", "en")
            logger.info("[%d/%d] %s [%s] %dw", i, len(todo), url[:70], lang,
                        p.get("word_count") or 0)
            try:
                en = translator.translate_long(p.get("text", ""), lang)
            except Exception as exc:
                logger.warning("Failed on %s: %s", url, exc)
                continue
            f.write(json.dumps({
                "url": url,
                "language": lang,
                "text_en": en,
                "translated": True,
                "retranslated_with": f"{args.model}|aggressive_antiloop",
            }, ensure_ascii=False) + "\n")
            f.flush()

    logger.info("Wrote overrides → %s", out_path)


if __name__ == "__main__":
    main()
