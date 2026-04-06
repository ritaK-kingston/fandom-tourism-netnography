#!/usr/bin/env python3
"""
NLP Pipeline — thematic coding and emotion detection for harvested
fan-tourism posts.

Segments posts into passages, generates BERT embeddings, classifies each
passage into the paper's three themes / ten sub-themes via cosine similarity,
and detects expressed emotions with zero-shot classification.

Usage
-----
    python -m analysis.nlp_pipeline                           # all posts
    python -m analysis.nlp_pipeline --input output/harvested_posts.jsonl
    python -m analysis.nlp_pipeline --sample 50               # random sample
    python -m analysis.nlp_pipeline --fandom harry_potter     # single fandom
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from pathlib import Path

import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from tqdm import tqdm
from transformers import pipeline as hf_pipeline

from .themes import THEMES, SUBTHEME_KEYS, EMOTION_LABELS

logger = logging.getLogger("nlp_pipeline")

# ---------------------------------------------------------------------------
# Segmentation
# ---------------------------------------------------------------------------

MIN_PASSAGE_WORDS = 30


def segment_post(text: str) -> list[str]:
    """Split a post into paragraph-level passages, merging very short ones."""
    raw = [p.strip() for p in re.split(r"\n+", text) if p.strip()]

    passages: list[str] = []
    buffer = ""
    for para in raw:
        if len(para.split()) < MIN_PASSAGE_WORDS:
            buffer = (buffer + " " + para).strip() if buffer else para
        else:
            if buffer:
                combined = buffer + " " + para
                passages.append(combined.strip())
                buffer = ""
            else:
                passages.append(para)
    if buffer:
        if passages:
            passages[-1] = passages[-1] + " " + buffer
        else:
            passages.append(buffer)

    return [p for p in passages if len(p.split()) >= MIN_PASSAGE_WORDS]


# ---------------------------------------------------------------------------
# Embedding
# ---------------------------------------------------------------------------

def load_embedding_model(model_name: str = "all-MiniLM-L6-v2") -> SentenceTransformer:
    logger.info("Loading sentence-transformer: %s", model_name)
    return SentenceTransformer(model_name)


def embed_passages(model: SentenceTransformer, passages: list[str], batch_size: int = 32) -> np.ndarray:
    return model.encode(passages, batch_size=batch_size, show_progress_bar=False, convert_to_numpy=True)


# ---------------------------------------------------------------------------
# Theme classification via cosine similarity
# ---------------------------------------------------------------------------

def build_theme_descriptions() -> list[tuple[str, str, str]]:
    """Return (theme_key, subtheme_key, description) for each sub-theme."""
    items = []
    for theme_key, theme in THEMES.items():
        for sub_key, sub in theme["subthemes"].items():
            desc = f'{theme["label"]} — {sub["label"]}: {sub["description"]}'
            items.append((theme_key, sub_key, desc))
    return items


def classify_themes_embedding(
    model: SentenceTransformer,
    passage_embeddings: np.ndarray,
    passages: list[str],
    threshold: float = 0.30,
) -> list[list[dict]]:
    """
    Classify passages against sub-theme descriptions using cosine similarity.
    Returns a list (per passage) of matched sub-themes with scores.
    """
    theme_items = build_theme_descriptions()
    theme_texts = [desc for _, _, desc in theme_items]
    theme_embeddings = model.encode(theme_texts, convert_to_numpy=True)

    theme_embeddings = theme_embeddings / np.linalg.norm(theme_embeddings, axis=1, keepdims=True)
    passage_norms = passage_embeddings / np.linalg.norm(passage_embeddings, axis=1, keepdims=True)

    similarities = passage_norms @ theme_embeddings.T

    results = []
    for i in range(len(passages)):
        matched = []
        for j, (theme_key, sub_key, _) in enumerate(theme_items):
            score = float(similarities[i, j])
            if score >= threshold:
                matched.append({
                    "theme": theme_key,
                    "subtheme": sub_key,
                    "theme_label": THEMES[theme_key]["label"],
                    "subtheme_label": THEMES[theme_key]["subthemes"][sub_key]["label"],
                    "score": round(score, 4),
                })
        matched.sort(key=lambda x: x["score"], reverse=True)
        results.append(matched)
    return results


# ---------------------------------------------------------------------------
# Keyword boosting
# ---------------------------------------------------------------------------

def keyword_boost(passage: str, theme_results: list[dict]) -> list[dict]:
    """Boost scores for sub-themes whose keywords appear in the passage."""
    lower = passage.lower()
    for match in theme_results:
        subtheme_data = THEMES[match["theme"]]["subthemes"][match["subtheme"]]
        hits = sum(1 for kw in subtheme_data["keywords"] if kw.lower() in lower)
        if hits > 0:
            match["keyword_hits"] = hits
            match["score"] = round(match["score"] + 0.05 * min(hits, 3), 4)
    theme_results.sort(key=lambda x: x["score"], reverse=True)
    return theme_results


# ---------------------------------------------------------------------------
# Emotion detection (zero-shot)
# ---------------------------------------------------------------------------

def load_emotion_classifier(device: int | str = -1):
    """Zero-shot classifier for emotion detection."""
    logger.info("Loading zero-shot emotion classifier")
    return hf_pipeline(
        "zero-shot-classification",
        model="facebook/bart-large-mnli",
        device=device,
    )


def detect_emotions(
    classifier,
    passages: list[str],
    top_k: int = 3,
    batch_size: int = 8,
) -> list[list[dict]]:
    """Detect top-k emotions per passage using zero-shot classification."""
    results = []
    for i in tqdm(range(0, len(passages), batch_size), desc="Emotion detection", unit="batch"):
        batch = passages[i : i + batch_size]
        truncated = [p[:512] for p in batch]
        try:
            outputs = classifier(truncated, EMOTION_LABELS, multi_label=True, batch_size=batch_size)
            if not isinstance(outputs, list):
                outputs = [outputs]
            for out in outputs:
                emotions = [
                    {"emotion": label, "score": round(score, 4)}
                    for label, score in zip(out["labels"][:top_k], out["scores"][:top_k])
                    if score > 0.15
                ]
                results.append(emotions)
        except Exception as exc:
            logger.warning("Emotion detection batch failed: %s", exc)
            results.extend([[] for _ in batch])
    return results


# ---------------------------------------------------------------------------
# Main pipeline class
# ---------------------------------------------------------------------------

class NLPPipeline:
    def __init__(self, input_path: str, output_dir: str = "output"):
        self.input_path = Path(input_path)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.coded_path = self.output_dir / "coded_passages.jsonl"
        self.summary_path = self.output_dir / "post_summaries.jsonl"

        if torch.cuda.is_available():
            self.device = 0
        elif torch.backends.mps.is_available():
            self.device = "mps"
        else:
            self.device = -1

    def load_posts(self, fandom: str | None = None, sample: int | None = None) -> list[dict]:
        posts = []
        with open(self.input_path) as f:
            for line in f:
                post = json.loads(line)
                if fandom and post.get("fandom") != fandom:
                    continue
                posts.append(post)
        if sample and sample < len(posts):
            import random
            random.seed(42)
            posts = random.sample(posts, sample)
        logger.info("Loaded %d posts", len(posts))
        return posts

    def run(self, fandom: str | None = None, sample: int | None = None, skip_emotions: bool = False):
        posts = self.load_posts(fandom=fandom, sample=sample)
        if not posts:
            print("No posts to process.")
            return

        embed_model = load_embedding_model()
        emotion_clf = None if skip_emotions else load_emotion_classifier(device=self.device)

        total_passages = 0
        total_coded = 0

        for post in tqdm(posts, desc="Processing posts", unit="post"):
            passages = segment_post(post["text"])
            if not passages:
                continue

            embeddings = embed_passages(embed_model, passages)
            theme_results = classify_themes_embedding(embed_model, embeddings, passages)

            if emotion_clf:
                emotion_results = detect_emotions(emotion_clf, passages)
            else:
                emotion_results = [[] for _ in passages]

            post_themes: dict[str, int] = {}
            post_emotions: dict[str, float] = {}

            for j, (passage, themes, emotions) in enumerate(zip(passages, theme_results, emotion_results)):
                themes = keyword_boost(passage, themes)

                for t in themes:
                    key = f'{t["theme"]}/{t["subtheme"]}'
                    post_themes[key] = post_themes.get(key, 0) + 1

                for e in emotions:
                    post_emotions[e["emotion"]] = max(
                        post_emotions.get(e["emotion"], 0), e["score"]
                    )

                record = {
                    "post_url": post["url"],
                    "post_domain": post["domain"],
                    "fandom": post["fandom"],
                    "language": post.get("language", "?"),
                    "passage_index": j,
                    "passage_text": passage,
                    "word_count": len(passage.split()),
                    "themes": themes,
                    "emotions": emotions,
                }
                with open(self.coded_path, "a") as f:
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")

                total_passages += 1
                if themes:
                    total_coded += 1

            summary = {
                "url": post["url"],
                "domain": post["domain"],
                "fandom": post["fandom"],
                "language": post.get("language", "?"),
                "title": post.get("title", ""),
                "total_passages": len(passages),
                "total_word_count": post.get("word_count", 0),
                "theme_counts": post_themes,
                "dominant_emotions": dict(
                    sorted(post_emotions.items(), key=lambda x: x[1], reverse=True)[:5]
                ),
            }
            with open(self.summary_path, "a") as f:
                f.write(json.dumps(summary, ensure_ascii=False) + "\n")

        self._print_summary(len(posts), total_passages, total_coded)

    def _print_summary(self, n_posts: int, n_passages: int, n_coded: int):
        print(f"\n{'='*60}")
        print("  NLP Pipeline complete")
        print(f"{'='*60}")
        print(f"  Posts processed:     {n_posts}")
        print(f"  Passages segmented:  {n_passages}")
        print(f"  Passages with theme: {n_coded}  ({n_coded*100//max(n_passages,1)}%)")
        print(f"  Coded passages:      {self.coded_path}")
        print(f"  Post summaries:      {self.summary_path}")
        print()


def main():
    parser = argparse.ArgumentParser(description="NLP Pipeline — thematic coding & emotion detection")
    parser.add_argument("--input", default="output/harvested_posts.jsonl", help="path to harvested JSONL")
    parser.add_argument("--output", default="output", help="output directory")
    parser.add_argument("--fandom", choices=["harry_potter", "game_of_thrones", "sherlock", "breaking_bad"])
    parser.add_argument("--sample", type=int, help="process a random sample of N posts")
    parser.add_argument("--skip-emotions", action="store_true", help="skip emotion detection (faster)")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    log_path = Path(args.output) / "nlp_pipeline.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stderr),
            logging.FileHandler(str(log_path), encoding="utf-8"),
        ],
    )

    pipe = NLPPipeline(input_path=args.input, output_dir=args.output)
    pipe.run(fandom=args.fandom, sample=args.sample, skip_emotions=args.skip_emotions)


if __name__ == "__main__":
    main()
