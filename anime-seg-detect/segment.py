#!/usr/bin/env python
"""Anime character segmentation (CPU-only, OpenCV 5 cv2.dnn, no PyTorch).

Cut anime/illustration characters from the background. Outputs a pixel-accurate
mask, a darkened-background cutout, and/or a transparent RGBA PNG.

Examples
--------
    python segment.py image.jpg                 # mask + cutout
    python segment.py image.jpg --alpha         # also a transparent RGBA png
    python segment.py image.jpg --overlay       # also a green-tint inspection overlay
    python segment.py folder/ --batch           # every image in a folder
    python segment.py image.jpg --threshold 0.6 --feather 5
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from animeseg import config
from animeseg.cv_loader import cv2
from animeseg.segmenter import (
    AnimeSegmenter,
    cutout,
    cutout_rgba,
    mask_png,
    overlay,
)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def _process_one(seg: AnimeSegmenter, img_path: Path, args, out_dir: Path) -> bool:
    img = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
    if img is None:
        print(f"[skip] cannot read {img_path}", file=sys.stderr)
        return False
    res = seg.segment(img, threshold=args.threshold, feather=args.feather)
    print(f"{img_path.name}: {res.explain()}")
    if args.no_save:
        return res.found

    stem = img_path.stem
    cv2.imwrite(str(out_dir / f"{stem}_mask.png"), mask_png(res))
    cv2.imwrite(str(out_dir / f"{stem}_cutout.png"), cutout(img, res))
    if args.alpha:
        cv2.imwrite(str(out_dir / f"{stem}_rgba.png"), cutout_rgba(img, res))
    if args.overlay:
        cv2.imwrite(str(out_dir / f"{stem}_overlay.png"), overlay(img, res))
    return res.found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Anime character vs background segmentation (CPU, cv2.dnn).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    ap.add_argument("input", help="Image file, or a folder with --batch.")
    ap.add_argument("--batch", action="store_true", help="Treat input as a folder.")
    ap.add_argument("--threshold", type=float, default=0.5, help="Foreground mask cutoff.")
    ap.add_argument("--feather", type=int, default=0, help="Edge-feather kernel (odd, 0=off).")
    ap.add_argument("--alpha", action="store_true", help="Also write a transparent RGBA png.")
    ap.add_argument("--overlay", action="store_true", help="Also write a tint overlay.")
    ap.add_argument("--out-dir", default="outputs")
    ap.add_argument("--no-save", action="store_true", help="Print only; write nothing.")
    ap.add_argument("--model", default=config.DEFAULT_MODEL)
    args = ap.parse_args(argv)

    seg = AnimeSegmenter(args.model)
    out_dir = Path(args.out_dir)
    if not args.no_save:
        out_dir.mkdir(parents=True, exist_ok=True)

    in_path = Path(args.input)
    if args.batch:
        if not in_path.is_dir():
            print(f"Error: --batch needs a folder, got {in_path}", file=sys.stderr)
            return 1
        files = sorted(p for p in in_path.iterdir()
                       if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
        if not files:
            print(f"No images found in {in_path}", file=sys.stderr)
            return 1
        n_ok = sum(_process_one(seg, f, args, out_dir) for f in files)
        print(f"\nDone: {n_ok}/{len(files)} had a character foreground.")
        return 0

    if not in_path.is_file():
        print(f"Error: file not found: {in_path}", file=sys.stderr)
        return 1
    _process_one(seg, in_path, args, out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
