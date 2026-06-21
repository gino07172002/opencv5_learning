#!/usr/bin/env python
"""High-quality background removal with BiRefNet (CPU, onnxruntime).

NOT a cv2.dnn tool — BiRefNet's Swin backbone runs wrong under OpenCV's DNN
engine, so inference uses onnxruntime (cv2 only for image I/O). Offline /
high-quality; CPU inference is slow (~30 s/image). For a fast cv2.dnn anime
cutout, use the sibling anime-seg-detect (ISNet).

Examples
--------
    python removebg.py image.jpg                 # mask + cutout
    python removebg.py image.jpg --alpha         # also a transparent RGBA png
    python removebg.py folder/ --batch           # recurses; mirrors subdirs
    python removebg.py image.jpg --threshold 0.6 --feather 5
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from birefnetbg import config
from birefnetbg.cv_loader import cv2
from birefnetbg.segmenter import (
    BiRefNetSegmenter,
    cutout,
    cutout_rgba,
    mask_png,
)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def _imwrite(path: Path, im) -> None:
    if not cv2.imwrite(str(path), im):
        raise OSError(f"failed to write {path} (disk full / permission / bad path?)")


def process(path: Path, seg: BiRefNetSegmenter, args, out_dir: Path,
            stem: str | None = None) -> str:
    """Returns 'OK' | 'UNREADABLE'."""
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        print(f"{path.name}: UNREADABLE — could not decode image.", file=sys.stderr)
        return "UNREADABLE"
    stem = stem if stem is not None else path.stem
    res = seg.segment(img, threshold=args.threshold, feather=args.feather)
    print(f"{path.name}: {res.explain()}")
    if args.no_save:
        return "OK"
    _imwrite(out_dir / f"{stem}_mask.png", mask_png(res))
    _imwrite(out_dir / f"{stem}_cutout.png", cutout(img, res))
    if args.alpha:
        _imwrite(out_dir / f"{stem}_rgba.png", cutout_rgba(img, res))
    print(f"  -> {out_dir / (stem + '_cutout.png')}"
          + ("  (+ rgba)" if args.alpha else "") + "  (+ mask)")
    return "OK"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="BiRefNet background removal (CPU, onnxruntime).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    ap.add_argument("input", help="Image file, or a folder with --batch.")
    ap.add_argument("--batch", action="store_true",
                    help="Treat input as a folder (recurses, mirrors subdirs).")
    ap.add_argument("--threshold", type=float, default=0.5, help="Mask cutoff on alpha.")
    ap.add_argument("--feather", type=int, default=0, help="Edge-feather kernel (odd, 0=off).")
    ap.add_argument("--alpha", action="store_true", help="Also write a transparent RGBA png.")
    ap.add_argument("--out-dir", default="outputs")
    ap.add_argument("--no-save", action="store_true", help="Print only.")
    ap.add_argument("--model", default=config.DEFAULT_MODEL)
    args = ap.parse_args(argv)

    if not (0.0 <= args.threshold <= 1.0):
        print("Error: --threshold must be in [0, 1].", file=sys.stderr)
        return 1

    try:
        seg = BiRefNetSegmenter(args.model)
    except (FileNotFoundError, ImportError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    out_dir = Path(args.out_dir)
    if not args.no_save:
        out_dir.mkdir(parents=True, exist_ok=True)

    in_path = Path(args.input)
    if args.batch:
        if not in_path.is_dir():
            print(f"Error: --batch needs a folder, got {in_path}", file=sys.stderr)
            return 1
        files = sorted(p for p in in_path.rglob("*")
                       if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
        if not files:
            print(f"No images found under {in_path}", file=sys.stderr)
            return 1
        statuses = []
        for f in files:
            rel = f.relative_to(in_path)
            sub_out = out_dir / rel.parent
            if not args.no_save:
                sub_out.mkdir(parents=True, exist_ok=True)
            try:
                statuses.append(process(f, seg, args, sub_out, stem=rel.stem))
            except OSError as exc:
                print(f"Error writing outputs for {f}: {exc}", file=sys.stderr)
                return 1
        bad = sum(1 for s in statuses if s != "OK")
        if bad:
            print(f"\n{bad}/{len(statuses)} image(s) were UNREADABLE.", file=sys.stderr)
        return 2 if bad else 0

    if not in_path.is_file():
        print(f"Error: file not found: {in_path}", file=sys.stderr)
        return 1
    try:
        status = process(in_path, seg, args, out_dir)
    except OSError as exc:
        print(f"Error writing outputs: {exc}", file=sys.stderr)
        return 1
    return 2 if status != "OK" else 0


if __name__ == "__main__":
    raise SystemExit(main())
