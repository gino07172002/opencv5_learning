#!/usr/bin/env python
"""Register a specific anime character/prop into the library (CPU-only).

Give an example image and a name; optionally restrict to a box or a mask around
the character. Repeat to add several examples to the same name (more examples =
more robust across pose/art-style).

Examples
--------
    python register.py add Alice ref1.jpg
    python register.py add Alice ref2.jpg --box 120,40,300,500
    python register.py add Alice ref3.jpg --mask ref3_mask.png
    python register.py list
    python register.py remove Alice
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

from chardet import config
from chardet.cv_loader import cv2
from chardet.embedder import CcipEmbedder
from chardet.library import CharacterLibrary

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass


def _parse_box(s):
    if not s:
        return None
    parts = s.split(",")
    if len(parts) != 4:
        raise SystemExit("Error: --box must be x,y,w,h")
    return tuple(int(p) for p in parts)


def _apply_region(img, box, mask_path):
    """Crop to box and/or keep only mask pixels (background -> white)."""
    out = img
    if mask_path:
        m = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
        if m is None:
            raise SystemExit(f"Error: cannot read mask {mask_path}")
        if m.shape[:2] != img.shape[:2]:
            m = cv2.resize(m, (img.shape[1], img.shape[0]))
        binm = m > 127
        white = np.full_like(out, 255)
        white[binm] = out[binm]
        out = white
        ys, xs = np.where(binm)              # tighten to mask bbox
        if len(xs):
            out = out[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    if box:
        x, y, w, h = box
        out = out[max(0, y):y + h, max(0, x):x + w]
    return out


def _load_lib(path) -> CharacterLibrary:
    p = Path(path)
    return CharacterLibrary.load(p) if p.is_file() else CharacterLibrary()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Register characters for char-detect.")
    ap.add_argument("--library", default=config.DEFAULT_LIBRARY)
    ap.add_argument("--ccip-model", default=config.DEFAULT_CCIP_MODEL)
    ap.add_argument("--ccip-metrics", default=config.DEFAULT_CCIP_METRICS)
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("add", help="Add an example image to a character.")
    a.add_argument("name")
    a.add_argument("image")
    a.add_argument("--box", help="x,y,w,h region in the example.")
    a.add_argument("--mask", help="mask PNG (white = character).")
    a.add_argument("--face-model", default=config.DEFAULT_FACE_MODEL,
                   help="Face detector (used when no --box/--mask given).")

    sub.add_parser("list", help="List registered characters.")
    r = sub.add_parser("remove", help="Remove a character.")
    r.add_argument("name")

    args = ap.parse_args(argv)

    if args.cmd == "list":
        lib = _load_lib(args.library)
        if not lib.names:
            print("(library empty)")
        for n in lib.names:
            print(f"  {n}: {lib.count(n)} example(s)")
        print(f"threshold = {lib.threshold:.3f}")
        return 0

    if args.cmd == "remove":
        lib = _load_lib(args.library)
        ok = lib.remove(args.name)
        lib.save(args.library)
        print(f"{'Removed' if ok else 'No such character'}: {args.name}")
        return 0 if ok else 1

    # add
    img = cv2.imread(args.image, cv2.IMREAD_COLOR)
    if img is None:
        print(f"Error: cannot read image {args.image}", file=sys.stderr)
        return 1
    box, mask = _parse_box(args.box), args.mask
    if box or mask:
        crop = _apply_region(img, box, mask)
    else:
        # No region given: auto-detect the face (CCIP matches best on faces).
        from chardet.detector import PersonDetector, expand_face
        h, w = img.shape[:2]
        faces = PersonDetector(args.face_model).detect_faces(img, conf=0.25)
        if faces:
            fb = max(faces, key=lambda b: b.w * b.h)
            eb = expand_face(fb, w, h)
            crop = img[eb.y:eb.y + eb.h, eb.x:eb.x + eb.w]
            print(f"  (auto-detected face at {fb.xyxy})")
        else:
            crop = img
            print("  (no face detected; using the whole image — consider --box/--mask)")
    if crop.size == 0:
        print("Error: region/box produced an empty crop.", file=sys.stderr)
        return 1

    embedder = CcipEmbedder(args.ccip_model, args.ccip_metrics)
    lib = _load_lib(args.library)
    lib.threshold = embedder.threshold
    n = lib.add(args.name, embedder.embed(crop))
    lib.save(args.library)
    print(f'Registered "{args.name}" (now {n} example(s)) -> {args.library}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
