"""Re-score coded passages against the (revised) themes.py sub-theme frame.

Re-encodes each passage's English text and recomputes sub-theme cosine
similarity + keyword boost EXACTLY as nlp_pipeline.classify_passage does, then
rewrites the theme/subtheme/score/all_sims/confidence_band fields. Emotion
fields and text are preserved unchanged (they do not depend on the theme frame),
so this avoids re-running the slow zero-shot emotion model.

Backs up the input first.

Usage:
    python3 recode_passages.py --input output/coded_passages_merged.jsonl
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

from themes import THEMES, SUBTHEME_KEYS

EMBED_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"
THEME_THRESHOLD = 0.30
KEYWORD_BOOST = 0.05


def confidence_band(score: float) -> str:
    if score >= 0.45:
        return "high"
    if score >= THEME_THRESHOLD:
        return "mid"
    return "low"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="output/coded_passages_merged.jsonl")
    args = ap.parse_args()

    path = Path(args.input)
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    print(f"Loaded {len(rows)} passages from {path}")

    # Build sub-theme anchors from the current themes.py.
    keys, descs, kwlists = [], [], []
    for tkey, skey in SUBTHEME_KEYS:
        sub = THEMES[tkey]["subthemes"][skey]
        keys.append((tkey, skey))
        descs.append(sub["description"])
        kwlists.append([k.lower() for k in sub["keywords"]])
    print(f"Sub-themes: {len(keys)} -> {[f'{t}/{s}' for t, s in keys]}")

    embedder = SentenceTransformer(EMBED_MODEL)
    sub_embs = embedder.encode(descs, convert_to_numpy=True, normalize_embeddings=True)

    passages = [(r.get("passage_en") or r.get("passage_original") or "") for r in rows]
    t0 = time.time()
    emb = embedder.encode(passages, convert_to_numpy=True, normalize_embeddings=True,
                          batch_size=64, show_progress_bar=True)
    sims_all = emb @ sub_embs.T  # (N, 7)
    print(f"Encoded + scored in {time.time()-t0:.1f}s")

    shutil.copy2(path, path.with_suffix(path.suffix + ".pre_7subtheme.bak"))

    n_coded = 0
    with open(path, "w", encoding="utf-8") as f:
        for r, sims in zip(rows, sims_all):
            sims = sims.copy()
            low = (r.get("passage_en") or "").lower()
            boosted = []
            for i, kws in enumerate(kwlists):
                if any(kw in low for kw in kws):
                    sims[i] += KEYWORD_BOOST
                    boosted.append(i)
            best = int(np.argmax(sims))
            best_score = float(sims[best])
            tkey, skey = keys[best]
            coded = best_score >= THEME_THRESHOLD
            r["theme"] = tkey if coded else None
            r["subtheme"] = skey if coded else None
            r["score"] = best_score
            r["boosted"] = best in boosted
            r["all_sims"] = {f"{t}/{s}": float(sims[i]) for i, (t, s) in enumerate(keys)}
            r["confidence_band"] = confidence_band(best_score)
            if coded:
                n_coded += 1
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"Recoded: {n_coded} coded (>= {THEME_THRESHOLD}) of {len(rows)}")
    print(f"Backup: {path.with_suffix(path.suffix + '.pre_7subtheme.bak')}")


if __name__ == "__main__":
    main()
