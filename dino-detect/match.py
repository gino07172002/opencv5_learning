#!/usr/bin/env python
"""Example-based (one-shot) visual detection with DINOv2 (CPU-only, cv2.dnn).

Find regions in a TARGET image that look like an EXAMPLE image (optionally a box
around the object in the example). No text, no training, no PyTorch.

Examples
--------
    # whole example image as the reference
    python match.py --example dog.jpg --target scene.jpg

    # restrict the reference to a box in the example: x,y,w,h
    python match.py --example dog.jpg --example-box 100,50,200,200 --target scene.jpg

    # tune the cutoff / just print the explanation
    python match.py --example dog.jpg --target scene.jpg --threshold 0.45 --no-save
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dinodet import config
from dinodet.cv_loader import cv2
from dinodet.encoder import DinoEncoder
from dinodet.matcher import (
    ExampleMatcher,
    make_overlay,
    mask_to_png,
    reference_vector,
)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass


def _parse_box(s: str | None) -> tuple[int, int, int, int] | None:
    if not s:
        return None
    parts = s.split(",")
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("--example-box must be x,y,w,h")
    return tuple(int(p) for p in parts)  # type: ignore[return-value]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="One-shot visual detection by example (DINOv2, cv2.dnn, CPU).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    ap.add_argument("--example", required=True, help="Example image (what to look for).")
    ap.add_argument("--example-box", help="Box in the example: x,y,w,h (orig pixels).")
    ap.add_argument("--target", required=True, help="Target image to search in.")
    ap.add_argument("--threshold", type=float, default=0.35,
                    help="Cosine mask cutoff. DINOv2 patch cosines run lower than "
                         "CLIP's; 0.3-0.45 is a typical useful range.")
    ap.add_argument("--out-dir", default="outputs")
    ap.add_argument("--no-save", action="store_true", help="Print explanation only.")
    ap.add_argument("--model", default=config.DEFAULT_MODEL)
    args = ap.parse_args(argv)

    try:
        box = _parse_box(args.example_box)
    except argparse.ArgumentTypeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    example = cv2.imread(args.example, cv2.IMREAD_COLOR)
    if example is None:
        print(f"Error: failed to read example image: {args.example}", file=sys.stderr)
        return 1
    target = cv2.imread(args.target, cv2.IMREAD_COLOR)
    if target is None:
        print(f"Error: failed to read target image: {args.target}", file=sys.stderr)
        return 1

    encoder = DinoEncoder(args.model)
    matcher = ExampleMatcher(encoder)

    ex_feats = encoder.encode(example)
    ref = reference_vector(ex_feats, box=box)
    res = matcher.match(target, ref, threshold=args.threshold)

    src = f'"{args.example}"' + (f" box {args.example_box}" if box else " (whole image)")
    print(f"Example: {src}")
    print(f"Target : \"{args.target}\"")
    print(res.explain())

    if not args.no_save:
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = f"{Path(args.example).stem}__in__{Path(args.target).stem}"
        cv2.imwrite(str(out_dir / f"{stem}_overlay.png"), make_overlay(target, res))
        cv2.imwrite(str(out_dir / f"{stem}_mask.png"), mask_to_png(res))
        print(f"  -> {out_dir / (stem + '_overlay.png')}")
        print(f"  -> {out_dir / (stem + '_mask.png')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
