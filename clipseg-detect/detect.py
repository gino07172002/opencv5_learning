#!/usr/bin/env python
"""CPU-only open-vocabulary, mask-based, explainable detection (CLIPSeg + OpenCV 5).

Given an image and one or more free-text prompts, produces a per-pixel heatmap,
a binary mask, bounding boxes, and a one-line explanation — no PyTorch, all
inference through cv2.dnn.

Examples
--------
    # single prompt -> overlay + mask + explanation
    python detect.py gallery/dog_1.jpg "a dog"

    # several prompts at once
    python detect.py photo.jpg "a dog" "a cat" "a sofa" --topk-boxes 3

    # competitive labeling: which prompt wins each pixel
    python detect.py photo.jpg "a dog" "a cat" --compete
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

import json

from clipsegdet import config
from clipsegdet.cv_loader import cv2
from clipsegdet.detector import (
    ClipSegDetector,
    make_multi_overlay,
    make_overlay,
    mask_to_png,
)

# Windows consoles default to cp950/cp1252; force UTF-8 so explanations print.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass


def _slug(text: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in text).strip("_")[:40]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Open-vocabulary CLIPSeg detection (CPU-only, cv2.dnn).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    ap.add_argument("image", help="Path to the input image.")
    ap.add_argument("prompts", nargs="*", help="One or more free-text prompts.")
    ap.add_argument("--classes", help="JSON file with a list of prompts (custom object set).")
    ap.add_argument("--threshold", type=float, default=0.5, help="Mask probability threshold.")
    ap.add_argument("--out-dir", default="outputs", help="Where to write overlays/masks.")
    ap.add_argument("--no-save", action="store_true", help="Print explanations only; write nothing.")
    ap.add_argument("--multi", action="store_true",
                    help="Multi-object detection: mutually-exclusive (argmax) labeled regions + JSON.")
    ap.add_argument("--compete", action="store_true",
                    help="Per-pixel argmax across prompts (which prompt wins where).")
    ap.add_argument("--model", default=config.DEFAULT_MODEL)
    ap.add_argument("--vocab", default=config.DEFAULT_VOCAB)
    ap.add_argument("--merges", default=config.DEFAULT_MERGES)
    args = ap.parse_args(argv)

    # Resolve the prompt list: positional prompts and/or a --classes JSON file.
    prompts: list[str] = list(args.prompts)
    if args.classes:
        try:
            with open(args.classes, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
        except FileNotFoundError:
            print(f"Error: classes file not found: {args.classes}", file=sys.stderr)
            return 1
        except json.JSONDecodeError as exc:
            print(f"Error: {args.classes} is not valid JSON ({exc}).", file=sys.stderr)
            return 1
        if not isinstance(loaded, list) or not all(isinstance(p, str) for p in loaded):
            print(f"Error: {args.classes} must be a JSON array of strings.", file=sys.stderr)
            return 1
        prompts.extend(loaded)
    if not prompts:
        print("Error: provide at least one prompt (positional or via --classes).", file=sys.stderr)
        return 1

    img = cv2.imread(args.image, cv2.IMREAD_COLOR)
    if img is None:
        print(f"Error: failed to read image: {args.image}", file=sys.stderr)
        return 1

    detector = ClipSegDetector(args.model, args.vocab, args.merges)
    out_dir = Path(args.out_dir)
    stem = Path(args.image).stem
    if not args.no_save:
        out_dir.mkdir(parents=True, exist_ok=True)

    # ---- multi-object mode (mutually-exclusive argmax) ----
    if (args.multi or args.compete) and len(prompts) > 1:
        multi = detector.detect_objects(img, prompts, threshold=args.threshold)
        print(f"Multi-object detection over {len(prompts)} prompts:")
        for line in multi.explain():
            print(line)
        if not args.no_save:
            overlay = make_multi_overlay(img, multi)
            opath = out_dir / f"{stem}_multi.png"
            cv2.imwrite(str(opath), overlay)
            jpath = out_dir / f"{stem}_multi.json"
            with open(jpath, "w", encoding="utf-8") as fh:
                json.dump(multi.to_dict(), fh, indent=2, ensure_ascii=False)
            print(f"  -> {opath}")
            print(f"  -> {jpath}")
        return 0

    # ---- per-prompt detection ----
    rc = 0
    for prompt in prompts:
        det = detector.detect(img, prompt, threshold=args.threshold)
        print(det.explain())
        if not args.no_save:
            base = f"{stem}_{_slug(prompt)}"
            cv2.imwrite(str(out_dir / f"{base}_overlay.png"), make_overlay(img, det))
            cv2.imwrite(str(out_dir / f"{base}_mask.png"), mask_to_png(det))
            print(f"  -> {out_dir / (base + '_overlay.png')}")
            print(f"  -> {out_dir / (base + '_mask.png')}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
