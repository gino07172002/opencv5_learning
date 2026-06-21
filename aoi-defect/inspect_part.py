#!/usr/bin/env python
"""Hybrid AOI surface-defect inspection on a single image (CPU-only).

Runs both halves and fuses them:
  [CLASSIC]     align to golden template + adaptive-threshold difference (imgproc)
  [OpenCV5-DNN] DINOv2 patch anomaly heatmap via the OpenCV 5 cv2.dnn engine
  FUSED         union, each region tagged by which half found it

(Named inspect_part.py, not inspect.py: a module named ``inspect`` shadows the
Python standard library's ``inspect``, which numpy imports internally.)

Examples
--------
    python inspect_part.py data/capsule/test/scratch/000.png
    python inspect_part.py part.png --dnn-threshold 0.30
    python inspect_part.py data/capsule/test --batch        # recurses subfolders
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from aoidet import config
from aoidet.cv_loader import cv2
from aoidet.fusion import render
from aoidet.pipeline import Reference, inspect, validate_threshold

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}


def process(path: Path, ref: Reference, args, out_dir: Path,
            stem: str | None = None) -> str:
    """Inspect one part. Returns a status: 'PASS' | 'DEFECT' | 'ALIGNMENT_FAILED'
    | 'UNREADABLE' (the caller maps these to a process exit code)."""
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        print(f"{path.name}: UNREADABLE — could not decode image.", file=sys.stderr)
        return "UNREADABLE"
    # Output stem: caller may pass a collision-free name (e.g. "scratch__000")
    # for batch runs where many files share a basename across subfolders.
    stem = stem if stem is not None else path.stem
    r = inspect(img, ref, dnn_threshold=args.dnn_threshold, verbose=True)
    sc = r.fused.source_counts()
    if not r.aligned_ok:
        verdict = "ALIGNMENT_FAILED"
        print(f"{path.name}: {verdict} — part could not be aligned to the template; "
              f"not inspected (no defect verdict).")
    else:
        verdict = "DEFECT" if r.fused.is_defective else "PASS"
        print(f"{path.name}: {verdict} — {len(r.fused.regions)} region(s) "
              f"[classic={sc['classic']} dnn={sc['dnn']} both={sc['both']}], "
              f"area={r.fused.defect_area}px")
    if args.no_save:
        return verdict

    def _imwrite(name, im):
        # cv2.imwrite returns False on failure (disk full, bad path, perms) —
        # never let that pass silently.
        if not cv2.imwrite(str(out_dir / name), im):
            raise OSError(f"failed to write {out_dir / name} "
                          "(disk full / permission / bad path?)")

    # FUSED overlay (red=classic, blue=dnn, green=both)
    _imwrite(f"{stem}_fused.png", render(r.aligned, r.fused))
    # [CLASSIC] mask
    _imwrite(f"{stem}_classic_mask.png", r.classic.mask.astype(np.uint8) * 255)
    # [OpenCV5-DNN] heatmap
    if r.dnn_map is not None:
        mx = max(float(r.dnn_map.max()), 1e-6)
        heat = cv2.applyColorMap(np.clip(r.dnn_map / mx * 255, 0, 255).astype(np.uint8),
                                 cv2.COLORMAP_JET)
        _imwrite(f"{stem}_dnn_heat.png", cv2.addWeighted(r.aligned, 0.6, heat, 0.4, 0))
    with open(out_dir / f"{stem}_report.json", "w", encoding="utf-8") as fh:
        json.dump({
            "image": path.name,
            "verdict": verdict,
            "defect_area_px": r.fused.defect_area,
            "source_counts": sc,
            "regions": [
                {"box": {"x": rg.box[0], "y": rg.box[1], "w": rg.box[2], "h": rg.box[3]},
                 "area": rg.area, "found_by": rg.source}
                for rg in r.fused.regions
            ],
        }, fh, indent=2, ensure_ascii=False)
    print(f"  -> {out_dir / (stem + '_fused.png')}  (+ classic_mask, dnn_heat, report.json)")
    return verdict


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Hybrid AOI defect inspection (CPU, cv2.dnn).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    ap.add_argument("input", help="Image file, or folder with --batch.")
    ap.add_argument("--batch", action="store_true",
                    help="Treat input as a folder (recurses into subfolders).")
    ap.add_argument("--dnn-threshold", type=float, default=None,
                    help="Override the reference's calibrated threshold.")
    ap.add_argument("--no-dnn", action="store_true",
                    help="Classic-only inspection (do not require DINOv2).")
    ap.add_argument("--out-dir", default="outputs")
    ap.add_argument("--no-save", action="store_true")
    ap.add_argument("--reference", default=config.DEFAULT_REFERENCE)
    ap.add_argument("--dnn-model", default=config.DEFAULT_DINO_MODEL)
    args = ap.parse_args(argv)

    if args.dnn_threshold is not None:
        try:
            validate_threshold(args.dnn_threshold, "--dnn-threshold")
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    try:
        ref = Reference.load(args.reference, args.dnn_model,
                             require_dnn=not args.no_dnn, use_dnn=not args.no_dnn)
    except FileNotFoundError as exc:
        print(f"Error: {exc}\nRun build_reference.py first.", file=sys.stderr)
        return 1
    except ValueError as exc:                 # model/bundle binding mismatch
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
        # Recurse so e.g. data/capsule/test (defects live in subfolders) works.
        files = sorted(p for p in in_path.rglob("*")
                       if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
        if not files:
            print(f"No images found under {in_path}", file=sys.stderr)
            return 1
        statuses = []
        for f in files:
            # Mirror the batch root's subdirectory structure under out_dir, so
            # outputs are collision-free for ANY folder layout (not just MVTec).
            rel = f.relative_to(in_path)
            sub_out = out_dir / rel.parent
            if not args.no_save:
                sub_out.mkdir(parents=True, exist_ok=True)
            try:
                statuses.append(process(f, ref, args, sub_out, stem=rel.stem))
            except OSError as exc:
                print(f"Error writing outputs for {f}: {exc}", file=sys.stderr)
                return 1
        bad = sum(1 for s in statuses if s in ("ALIGNMENT_FAILED", "UNREADABLE"))
        if bad:
            print(f"\n{bad}/{len(statuses)} part(s) were not inspected "
                  f"(ALIGNMENT_FAILED / UNREADABLE).", file=sys.stderr)
        return 2 if bad else 0
    if not in_path.is_file():
        print(f"Error: file not found: {in_path}", file=sys.stderr)
        return 1
    try:
        status = process(in_path, ref, args, out_dir)
    except OSError as exc:
        print(f"Error writing outputs: {exc}", file=sys.stderr)
        return 1
    # P2: a part that wasn't inspected must NOT look like success to automation.
    return 2 if status in ("ALIGNMENT_FAILED", "UNREADABLE") else 0


if __name__ == "__main__":
    raise SystemExit(main())
