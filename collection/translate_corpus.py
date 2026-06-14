#!/usr/bin/env python3
"""
NLLB-200 corpus translator.

Reads output/accepted/posts.jsonl and produces output/accepted/posts_translated.jsonl
where every non-English post has an extra field 'text_en' containing the
English translation. Original 'text' is preserved.

Translates passage-by-passage (paragraph-by-paragraph) and concatenates so we
don't blow past NLLB's 1024-token cap.

Usage
-----
    python translate_corpus.py
    python translate_corpus.py --limit 50           # for a smoke test
    python translate_corpus.py --resume             # skip already-translated
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from pathlib import Path

import torch
import yaml
from tqdm import tqdm
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

logger = logging.getLogger("translate_corpus")


# ─────────────────────────────────────────────────────────────────────────
# Preprocessing — strip patterns that trip NLLB-200 into degenerate
# repetition loops (date stamps, bracket-number sequences, residual Naver
# UI chrome, zero-width chars).
# ─────────────────────────────────────────────────────────────────────────

_NAVER_RESIDUAL_CHROME = [
    "조정 작게 보기 크게 보기",   # font-size adjustment row
    "작게 보기 크게 보기",
    "조정",
    "이 블로그의 체크인",          # blog check-in widget
    "이 장소의 다른 글",           # other posts at this place
    "저장 관심 장소를",           # save place
    "MY플레이스",
    "에 저장",
]


def preprocess_for_translation(text: str, language: str) -> str:
    """
    Strip Korean/Japanese formatting artefacts that consistently push
    NLLB-200 into a token-repetition trap (numbers + brackets + tabular
    chrome). Idempotent and inexpensive.
    """
    # Zero-width and similar invisible chars
    text = re.sub(r"[\u200b\u200c\u200d\ufeff\u202c\u202d]", "", text)

    # Korean / Japanese date stamps like "2024. 11. 9. 15:01" or "2026.1.8."
    text = re.sub(
        r"\b\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.\s*(\d{1,2}:\d{2})?",
        " ",
        text,
    )

    # Bare time stamps "15:01"
    text = re.sub(r"\b\d{1,2}:\d{2}\b", " ", text)

    if language == "ko":
        for pat in _NAVER_RESIDUAL_CHROME:
            text = text.replace(pat, " ")
        # Lone "가 " token that Naver mobile leaves after font controls
        text = re.sub(r"\s가\s", " ", text)
        # Korean emoticons that NLLB sometimes copies verbatim
        text = re.sub(r"[ㅋㅎㅠㅜㅡㅣ]{2,}", " ", text)

    # Bracket-only fragments left over from chrome stripping: "[ ]", "[]"
    text = re.sub(r"\[\s*\]", " ", text)

    # Collapse repeated punctuation that NLLB sometimes mirrors
    text = re.sub(r"([!?,.])\1{2,}", r"\1\1", text)

    # ── Hardened anti-loop rules (added after audit found degenerate output) ──
    # Standalone long number runs / map-coordinate noise that NLLB echoes.
    text = re.sub(r"\b\d[\d.,:\s]{6,}\d\b", " ", text)
    # Bullet / list glyphs and box-drawing chrome.
    text = re.sub(r"[•·▪◦※★☆▶▷◀■□→←↑↓〉〈»«]+", " ", text)
    # Collapse 3+ immediate repeats of the same word (e.g. "Market Market Market"
    # in the source widget) which is the single biggest loop trigger.
    text = re.sub(r"(\b\w[\w']*\b)(\s+\1){2,}", r"\1", text, flags=re.IGNORECASE)
    # Drop lines that are >60% digits/punctuation (tabular chrome).
    kept = []
    for ln in text.split("\n"):
        s = ln.strip()
        if not s:
            continue
        noise = sum(1 for c in s if not c.isalpha() and not c.isspace())
        if len(s) >= 8 and noise / len(s) > 0.6:
            continue
        kept.append(ln)
    text = "\n".join(kept)

    # Collapse whitespace
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{2,}", "\n", text).strip()
    return text

# ISO 639-1 → NLLB-200 BCP-47-style code
LANG_TO_NLLB = {
    "en": "eng_Latn",
    "es": "spa_Latn",
    "fr": "fra_Latn",
    "de": "deu_Latn",
    "it": "ita_Latn",
    "pt": "por_Latn",
    "nl": "nld_Latn",
    "ru": "rus_Cyrl",
    "ja": "jpn_Jpan",
    "ko": "kor_Hang",
    "zh": "zho_Hans",
    "zh-Hant": "zho_Hant",
    "th": "tha_Thai",
    "id": "ind_Latn",
    "vi": "vie_Latn",
    "ar": "arb_Arab",
}


class NllbTranslator:
    def __init__(self, model_name: str = "facebook/nllb-200-3.3B",
                 target_lang: str = "eng_Latn", fp16: bool = True,
                 no_repeat_ngram_size: int = 6, repetition_penalty: float = 1.3,
                 num_beams: int = 4, max_new_tokens_factor: float | None = None):
        # Tunable anti-loop decode params. The defaults match the prior
        # behaviour; the re-translation pass uses a more aggressive config
        # (smaller no_repeat_ngram, higher penalty, output-length cap).
        self.no_repeat_ngram_size = no_repeat_ngram_size
        self.repetition_penalty = repetition_penalty
        self.num_beams = num_beams
        self.max_new_tokens_factor = max_new_tokens_factor
        if torch.cuda.is_available():
            self.device = torch.device("cuda")
        elif torch.backends.mps.is_available():
            self.device = torch.device("mps")
        else:
            self.device = torch.device("cpu")
        # fp16 only buys memory on GPU/MPS — CPU stays fp32 for stability
        self.dtype = torch.float16 if (fp16 and self.device.type != "cpu") else torch.float32
        logger.info("Loading %s on %s (%s) …", model_name, self.device, self.dtype)

        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(
            model_name, torch_dtype=self.dtype
        ).to(self.device)
        self.model.eval()
        self.target_lang = target_lang
        self.target_token_id = self.tokenizer.convert_tokens_to_ids(target_lang)

    def translate_chunk(self, text: str, source_lang: str, max_length: int = 1024) -> str:
        self.tokenizer.src_lang = source_lang
        inputs = self.tokenizer(
            text, return_tensors="pt", truncation=True, max_length=max_length
        ).to(self.device)
        gen_kwargs = dict(
            forced_bos_token_id=self.target_token_id,
            num_beams=self.num_beams,
            no_repeat_ngram_size=self.no_repeat_ngram_size,
            repetition_penalty=self.repetition_penalty,
            length_penalty=1.0,
            early_stopping=True,
        )
        # Cap output length relative to input so a loop can't fill the whole
        # 1024-token window with garbage.
        if self.max_new_tokens_factor:
            in_len = int(inputs["input_ids"].shape[1])
            gen_kwargs["max_new_tokens"] = max(64, int(in_len * self.max_new_tokens_factor))
        else:
            gen_kwargs["max_length"] = max_length
        with torch.no_grad():
            generated = self.model.generate(**inputs, **gen_kwargs)
        return self.tokenizer.batch_decode(generated, skip_special_tokens=True)[0]

    def translate_long(self, text: str, source_lang_iso: str, max_chars_per_chunk: int = 2000) -> str:
        nllb_code = LANG_TO_NLLB.get(source_lang_iso)
        if nllb_code is None or nllb_code == self.target_lang:
            return text
        # Strip patterns known to trip NLLB into degenerate generation
        text = preprocess_for_translation(text, source_lang_iso)
        # Split on paragraph then re-pack into ≤max_chars chunks
        paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
        chunks: list[str] = []
        buf = ""
        for p in paragraphs:
            if len(buf) + len(p) + 2 <= max_chars_per_chunk:
                buf = (buf + "\n" + p) if buf else p
            else:
                if buf:
                    chunks.append(buf)
                if len(p) > max_chars_per_chunk:
                    # Hard-split very long paragraphs
                    for i in range(0, len(p), max_chars_per_chunk):
                        chunks.append(p[i : i + max_chars_per_chunk])
                    buf = ""
                else:
                    buf = p
        if buf:
            chunks.append(buf)

        translated_chunks: list[str] = []
        for chunk in chunks:
            try:
                translated_chunks.append(self.translate_chunk(chunk, nllb_code))
            except Exception as exc:
                logger.warning("Translation failed on chunk: %s", exc)
                translated_chunks.append("")
        return "\n\n".join(translated_chunks)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--input",  default=None, help="Input JSONL (overrides config default)")
    parser.add_argument("--output", default=None, help="Output JSONL (overrides config default)")
    parser.add_argument("--model", default=None, help="HF model id (overrides config default)")
    parser.add_argument("--limit", type=int, default=None, help="Process only first N records")
    parser.add_argument("--resume", action="store_true", help="Skip URLs already in output")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stderr)],
    )

    with open(args.config) as fh:
        cfg = yaml.safe_load(fh)

    out_dir = Path(cfg["output"]["directory"])
    in_path = Path(args.input) if args.input else out_dir / "accepted" / "posts.jsonl"
    out_path = Path(args.output) if args.output else out_dir / "accepted" / "posts_translated.jsonl"

    if not in_path.exists():
        logger.error("No accepted corpus at %s — run narrative_harvester.py first.", in_path)
        sys.exit(1)

    posts = [json.loads(line) for line in in_path.read_text().splitlines() if line.strip()]
    if args.limit:
        posts = posts[: args.limit]

    already: set[str] = set()
    if args.resume and out_path.exists():
        for line in out_path.read_text().splitlines():
            try:
                already.add(json.loads(line)["url"])
            except (json.JSONDecodeError, KeyError):
                continue

    translator = NllbTranslator(
        model_name=args.model or cfg["translation"].get("model", "facebook/nllb-200-3.3B"),
        target_lang=cfg["translation"].get("target_lang", "eng_Latn"),
        fp16=cfg["translation"].get("fp16", True),
    )

    mode = "a" if args.resume else "w"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, mode) as f:
        for post in tqdm(posts, desc="Translating", unit="post"):
            if post["url"] in already:
                continue
            lang_iso = post.get("language", "en")
            if lang_iso == "en":
                post["text_en"] = post.get("text_en") or post["text"]
                post["translated"] = False
            else:
                logger.debug("Translating %s [%s] …", post["url"], lang_iso)
                post["text_en"] = translator.translate_long(post["text"], lang_iso)
                post["translated"] = True
            f.write(json.dumps(post, ensure_ascii=False) + "\n")
            f.flush()

    logger.info("Wrote %s", out_path)


if __name__ == "__main__":
    main()
