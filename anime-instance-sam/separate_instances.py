#!/usr/bin/env python
"""Separate overlapping anime characters into per-instance masks (CPU-only).

Box-prompted SAM (MobileSAM) gives one mask per character; overlaps are resolved
by per-pixel argmax and refined against the anime foreground matte. This cleanly
splits characters whose bodies overlap — including the hard case of a
dark-skinned and a light-skinned character touching, where a single foreground
matte would merge them.

Examples
--------
    python separate_instances.py samples/h.jpg                 # masks + overlay
    python separate_instances.py samples/h.jpg --cutouts       # per-instance RGBA
    python separate_instances.py samples/ --batch
    python separate_instances.py samples/h.jpg --no-save       # print only
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

from instsam import config
from instsam.animeseg import AnimeForeground
from instsam.cv_loader import cv2
from instsam.detectors import YoloDetector
from instsam.pipeline import InstanceResult, InstanceSeparator
from instsam.sam import SamSegmenter

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

# Distinct, high-contrast colors for instance overlays (BGR).
PALETTE = [
    (60, 76, 231), (113, 204, 46), (219, 152, 52), (182, 89, 155),
    (15, 196, 241), (94, 73, 52), (60, 20, 220), (43, 134, 0),
]


def _color(i: int) -> tuple[int, int, int]:
    return PALETTE[i % len(PALETTE)]


def overlay_instances(img, res: InstanceResult, alpha: float = 0.5):
    """Color each instance region and draw its prompt box + index."""
    out = img.copy()
    tint = img.copy()
    for k in range(1, len(res.instances) + 1):
        tint[res.labels == k] = _color(k - 1)
    cv2.addWeighted(tint, alpha, out, 1 - alpha, 0, dst=out)
    for i, inst in enumerate(res.instances, 1):
        col = _color(i - 1)
        x, y, w, h = inst.box.x, inst.box.y, inst.box.w, inst.box.h
        cv2.rectangle(out, (x, y), (x + w, y + h), col, 2)
        label = f"#{i} {inst.source} iou{inst.sam_iou:.2f}"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        cv2.rectangle(out, (x, y - th - 8), (x + tw + 6, y), col, -1)
        cv2.putText(out, label, (x + 3, y - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    (255, 255, 255), 2, cv2.LINE_AA)
    return out


def instance_mask(res: InstanceResult, k: int) -> np.ndarray:
    """uint8 0/255 mask for instance k (1-based), after overlap resolution."""
    return ((res.labels == k).astype(np.uint8)) * 255


def instance_cutout_rgba(img, res: InstanceResult, k: int) -> np.ndarray:
    """Transparent RGBA cutout of just instance k."""
    bgra = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
    bgra[:, :, 3] = (res.labels == k).astype(np.uint8) * 255
    return bgra


def _process_one(sep: InstanceSeparator, img_path: Path, args, out_dir: Path) -> bool:
    img = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
    if img is None:
        print(f"[skip] cannot read {img_path}", file=sys.stderr)
        return False
    res = sep.run(img, conf=args.conf, face_conf=args.face_conf, fg_min=args.fg_min)
    print(f"{img_path.name}: {res.explain()}")
    if args.no_save or not res.instances:
        return bool(res.instances)

    stem = img_path.stem
    cv2.imwrite(str(out_dir / f"{stem}_instances.png"), overlay_instances(img, res))
    for i in range(1, len(res.instances) + 1):
        cv2.imwrite(str(out_dir / f"{stem}_mask{i}.png"), instance_mask(res, i))
        if args.cutouts:
            cv2.imwrite(str(out_dir / f"{stem}_cutout{i}.png"),
                        instance_cutout_rgba(img, res, i))
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Separate overlapping anime characters with box-prompted SAM.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    ap.add_argument("input", help="Image file, or a folder with --batch.")
    ap.add_argument("--batch", action="store_true", help="Treat input as a folder.")
    ap.add_argument("--cutouts", action="store_true",
                    help="Also write a transparent RGBA cutout per instance.")
    ap.add_argument("--conf", type=float, default=0.3, help="Person-detector confidence.")
    ap.add_argument("--face-conf", type=float, default=0.25, help="Face-detector confidence.")
    ap.add_argument("--fg-min", type=float, default=0.3,
                    help="Anime-foreground floor for refinement (0 disables matte gating).")
    ap.add_argument("--no-fg", action="store_true",
                    help="Skip the anime-seg refinement (SAM masks only).")
    ap.add_argument("--out-dir", default="outputs")
    ap.add_argument("--no-save", action="store_true", help="Print only; write nothing.")
    ap.add_argument("--sam-encoder", default=config.DEFAULT_SAM_ENCODER)
    ap.add_argument("--sam-decoder", default=config.DEFAULT_SAM_DECODER)
    ap.add_argument("--person-model", default=config.DEFAULT_PERSON_MODEL)
    ap.add_argument("--face-model", default=config.DEFAULT_FACE_MODEL)
    ap.add_argument("--seg-model", default=config.DEFAULT_SEG_MODEL)
    args = ap.parse_args(argv)

    person = YoloDetector(args.person_model)
    face = YoloDetector(args.face_model) if Path(args.face_model).is_file() else None
    sam = SamSegmenter(args.sam_encoder, args.sam_decoder)
    fg = None
    if not args.no_fg and Path(args.seg_model).is_file():
        fg = AnimeForeground(args.seg_model)
    sep = InstanceSeparator(person, sam, face=face, foreground=fg)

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
        n_ok = sum(_process_one(sep, f, args, out_dir) for f in files)
        print(f"\nDone: {n_ok}/{len(files)} produced instances.")
        return 0

    if not in_path.is_file():
        print(f"Error: file not found: {in_path}", file=sys.stderr)
        return 1
    _process_one(sep, in_path, args, out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
