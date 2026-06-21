#!/usr/bin/env python
"""Find a registered character in new images (CPU-only).

Detects character instances (cv2.dnn YOLOv8), embeds each with CCIP
(onnxruntime), and matches against the library. Marks instances whose distance
to the target character is below the calibrated threshold.

Examples
--------
    python find.py scene.jpg --character Alice          # find Alice; box + label + JSON
    python find.py scene.jpg                            # label every instance with best match
    python find.py folder/ --batch --character Alice
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from chardet import config
from chardet.cv_loader import cv2
from chardet.detector import PersonDetector, expand_face
from chardet.embedder import CcipEmbedder
from chardet.library import CharacterLibrary

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
HIT = (0, 200, 0)
MISS = (120, 120, 120)


def process(img_path, face_det, embedder, lib, args, out_dir):
    img = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
    if img is None:
        print(f"[skip] cannot read {img_path}", file=sys.stderr)
        return
    h, w = img.shape[:2]
    # CCIP identity matches best on FACE crops (expanded to include hair).
    faces = face_det.detect_faces(img, conf=args.conf)
    records = []
    if not faces:
        # No faces: match the whole image (lower reliability).
        m = lib.best_match(embedder.embed(img), only=args.character)
        records.append((None, m))
    for fb in faces:
        eb = expand_face(fb, w, h)
        crop = img[eb.y:eb.y + eb.h, eb.x:eb.x + eb.w]
        if crop.size == 0:
            continue
        m = lib.best_match(embedder.embed(crop), only=args.character)
        records.append((eb, m))

    hits = sum(1 for _, m in records if m.is_match)
    tgt = f'"{args.character}"' if args.character else "any registered character"
    print(f"{Path(img_path).name}: {hits} match(es) for {tgt}")
    for b, m in records:
        loc = f"box={b.xyxy}" if b else "whole-image"
        tag = "MATCH" if m.is_match else "no-match"
        print(f"  [{tag}] {m.name or '-'} dist={m.distance:.3f} {loc}")

    if args.no_save:
        return
    vis = img.copy()
    for b, m in records:
        if b is None:
            continue
        col = HIT if m.is_match else MISS
        cv2.rectangle(vis, (b.x, b.y), (b.x + b.w, b.y + b.h), col, 3)
        if m.is_match or not args.character:
            label = f"{m.name} {m.distance:.2f}" if m.name else "?"
            cv2.putText(vis, label, (b.x + 3, max(14, b.y - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, col, 2, cv2.LINE_AA)
    stem = Path(img_path).stem
    cv2.imwrite(str(out_dir / f"{stem}_find.png"), vis)
    with open(out_dir / f"{stem}_find.json", "w", encoding="utf-8") as fh:
        json.dump({
            "image": Path(img_path).name,
            "target": args.character,
            "threshold": lib.threshold,
            "instances": [
                {"box": (None if b is None else {"x": b.x, "y": b.y, "w": b.w, "h": b.h}),
                 "match_name": m.name, "distance": round(m.distance, 4),
                 "is_match": m.is_match}
                for b, m in records
            ],
        }, fh, indent=2, ensure_ascii=False)
    print(f"  -> {out_dir / (stem + '_find.png')}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Find a registered character (CPU).")
    ap.add_argument("input", help="Image, or folder with --batch.")
    ap.add_argument("--character", help="Restrict to this registered name.")
    ap.add_argument("--batch", action="store_true")
    ap.add_argument("--conf", type=float, default=0.3, help="Person detection conf.")
    ap.add_argument("--out-dir", default="outputs")
    ap.add_argument("--no-save", action="store_true")
    ap.add_argument("--library", default=config.DEFAULT_LIBRARY)
    ap.add_argument("--ccip-model", default=config.DEFAULT_CCIP_MODEL)
    ap.add_argument("--ccip-metrics", default=config.DEFAULT_CCIP_METRICS)
    ap.add_argument("--face-model", default=config.DEFAULT_FACE_MODEL)
    args = ap.parse_args(argv)

    try:
        lib = CharacterLibrary.load(args.library)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if args.character and args.character not in lib.names:
        print(f"Error: '{args.character}' not in library. Known: {lib.names}", file=sys.stderr)
        return 1

    face_det = PersonDetector(args.face_model)
    embedder = CcipEmbedder(args.ccip_model, args.ccip_metrics)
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
        for f in files:
            process(f, face_det, embedder, lib, args, out_dir)
        return 0
    if not in_path.is_file():
        print(f"Error: file not found: {in_path}", file=sys.stderr)
        return 1
    process(in_path, face_det, embedder, lib, args, out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
