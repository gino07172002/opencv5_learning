#!/usr/bin/env python
"""Zero-shot classification demo over a labeled gallery (filename prefix = class).

For each image, compute cosine similarity against a text prompt per class and
assign the best-scoring class. Reports per-class text search top-k and an overall
zero-shot accuracy (filename prefix is treated as ground truth).

    python tools/classify_demo.py --gallery gallery --index gallery_index.npz
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

# Windows consoles default to cp950/cp1252 and choke on UTF-8 output; force UTF-8.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass

from clipsearch import config
from clipsearch.index import ImageIndex
from clipsearch.text_encoder import load_text_encoder

# class -> natural-language prompt used for zero-shot matching
CLASS_PROMPTS = {
    "dog": "a photo of a dog",
    "cat": "a photo of a cat",
    "mountain": "a photo of a mountain landscape",
    "city": "a photo of a city skyline",
    "food": "a photo of food on a plate",
    "beach": "a photo of a beach by the ocean",
}


def label_of(path: str) -> str:
    return Path(path).stem.split("_")[0]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--gallery", default="gallery")
    ap.add_argument("--index", default="gallery_index.npz")
    ap.add_argument("--topk", type=int, default=3)
    args = ap.parse_args()

    index = ImageIndex.load(args.index)
    text_enc = load_text_encoder(
        config.DEFAULT_TEXT_MODEL,
        vocab_path=config.DEFAULT_VOCAB,
        merges_path=config.DEFAULT_MERGES,
    )
    if text_enc is None:
        print("Text encoder unavailable; cannot run classification demo.")
        return 2

    classes = list(CLASS_PROMPTS)
    # Encode one text vector per class.
    text_vecs = np.vstack([text_enc.encode_text(CLASS_PROMPTS[c]) for c in classes])

    # ---- 1) per-class text search (top-k) ----
    print("=" * 60)
    print("文字搜尋 (每類一句, Top-%d)" % args.topk)
    print("=" * 60)
    for c in classes:
        q = text_vecs[classes.index(c)]
        results = index.search(q, topk=args.topk)
        print(f'\n"{CLASS_PROMPTS[c]}"')
        for rank, r in enumerate(results, 1):
            name = Path(r.path).name
            hit = "✓" if label_of(r.path) == c else " "
            print(f"  {rank}. [{hit}] {r.score:.4f}  {name}")

    # ---- 2) zero-shot classification accuracy ----
    # scores[i, j] = cosine(image_i, class_j); image embeddings already L2-normed.
    scores = index.embeddings @ text_vecs.T   # (N, C)
    pred_idx = scores.argmax(axis=1)
    print("\n" + "=" * 60)
    print("零樣本分類 (每張圖 → 最相似的類別 prompt)")
    print("=" * 60)
    correct = 0
    per_class = defaultdict(lambda: [0, 0])  # class -> [correct, total]
    confusion = []
    for i, path in enumerate(index.paths):
        truth = label_of(path)
        pred = classes[pred_idx[i]]
        ok = truth == pred
        correct += ok
        per_class[truth][1] += 1
        per_class[truth][0] += ok
        if not ok:
            confusion.append((Path(path).name, truth, pred, float(scores[i, pred_idx[i]])))

    total = len(index.paths)
    print(f"\n整體準確率: {correct}/{total} = {correct / total:.1%}\n")
    print("各類別:")
    for c in classes:
        cc, tt = per_class[c]
        print(f"  {c:<9} {cc}/{tt}")
    if confusion:
        print("\n分類錯誤的圖片:")
        for name, truth, pred, sc in confusion:
            print(f"  {name:<16} 真實={truth:<9} 預測={pred:<9} ({sc:.3f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
