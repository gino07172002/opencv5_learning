#!/usr/bin/env python
"""Evaluate the hybrid AOI pipeline on an MVTec category.

Reports, against the ground-truth masks, per-class IoU and hit-rate for the
[CLASSIC] half, the [OpenCV5-DNN] half, and the FUSED result, plus the good-part
false-positive rate. Fusion gives the best *hit-rate* and best per-class IoU on
structural defects; on macro-IoU the DNN half can edge out fusion (fusion's union
also unions false positives) — the numbers are printed so you can judge, not
assumed.

    python evaluate.py --category data/capsule
"""

from __future__ import annotations

import argparse
import statistics
import sys
from pathlib import Path

import numpy as np

from aoidet import config
from aoidet.cv_loader import cv2
from aoidet.fusion import fuse
from aoidet.pipeline import Reference, inspect, validate_threshold

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass


def _iou(a: np.ndarray, b: np.ndarray) -> float:
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else 0.0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--category", default=config.DEFAULT_CATEGORY_DIR)
    ap.add_argument("--reference", default=config.DEFAULT_REFERENCE)
    ap.add_argument("--dnn-model", default=config.DEFAULT_DINO_MODEL)
    ap.add_argument("--dnn-threshold", type=float, default=None,
                    help="Override the reference's calibrated threshold.")
    ap.add_argument("--no-dnn", action="store_true",
                    help="Evaluate the classic-only pipeline (do not require DINOv2).")
    ap.add_argument("--limit", type=int, default=0, help="Max test imgs per class (0=all).")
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
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    cat = Path(args.category)
    gt_root = cat / "ground_truth"
    test_root = cat / "test"
    classes = sorted(p.name for p in test_root.iterdir()
                     if p.is_dir() and p.name != "good")

    kinds = ("classic", "dnn", "fused")
    print(f"Evaluating {cat.name}: [CLASSIC] vs [OpenCV5-DNN] vs FUSED "
          f"(DNN {'on' if ref.dnn else 'off'}; "
          f"thr={args.dnn_threshold if args.dnn_threshold is not None else ref.dnn_threshold})\n")
    header = f"{'class':<16}{'CLASSIC':>18}{'OpenCV5-DNN':>18}{'FUSED':>18}"
    print(header)
    print(f"{'':16}{'IoU  hit%':>18}{'IoU  hit%':>18}{'IoU  hit%':>18}")

    # macro = per-class means, averaged equally across classes (one weighting).
    # Alignment failures are EXCLUDED from IoU/hit (an un-inspected part has no
    # meaningful defect score) and counted separately as an alignment-failure rate.
    macro = {k: {"iou": [], "hit": []} for k in kinds}
    align_fail = 0
    align_total = 0
    incomplete_classes: list[str] = []
    for cls in classes:
        files = sorted((test_root / cls).glob("*.png"))
        if args.limit:
            files = files[: args.limit]
        per = {k: {"iou": [], "hit": 0} for k in kinds}
        tot = 0
        for f in files:
            gp = gt_root / cls / f"{f.stem}_mask.png"
            if not gp.exists():
                continue
            img = cv2.imread(str(f))
            gt_raw = cv2.imread(str(gp), cv2.IMREAD_GRAYSCALE)
            if img is None or gt_raw is None:        # P2: unreadable -> hard fail
                which = f if img is None else gp
                print(f"Error: UNREADABLE image: {which}", file=sys.stderr)
                return 1
            r = inspect(img, ref, dnn_threshold=args.dnn_threshold)
            align_total += 1
            if not r.aligned_ok:
                align_fail += 1
                continue                       # not inspected -> not scored
            gt = cv2.resize(gt_raw, (ref.size, ref.size)) > 127
            masks = {"classic": r.classic.mask, "dnn": r.dnn_mask, "fused": r.fused.mask}
            tot += 1
            for k, m in masks.items():
                per[k]["iou"].append(_iou(m, gt))
                per[k]["hit"] += 1 if (m & gt).any() else 0
        if tot == 0:
            # Whole class had no inspectable image (e.g. all alignment-failed):
            # show N/A and mark the run incomplete rather than silently dropping it.
            incomplete_classes.append(cls)
            na = "   N/A".rjust(18)
            print(f"{cls:<16}{na}{na}{na}")
            continue
        cells = []
        for k in kinds:
            iou = statistics.mean(per[k]["iou"])
            hit = per[k]["hit"] / tot
            macro[k]["iou"].append(iou)        # per-class mean (macro)
            macro[k]["hit"].append(hit)        # per-class rate (macro)
            cells.append(f"{iou:.3f} {hit*100:4.0f}%")
        print(f"{cls:<16}{cells[0]:>18}{cells[1]:>18}{cells[2]:>18}")

    print("-" * len(header))
    if not macro["classic"]["iou"]:
        print("No inspected defect images (all alignment-failed or no GT). "
              f"Alignment failures: {align_fail}/{align_total}.")
        return 1
    # MEAN = macro-average over the classes that HAD inspectable images.
    label = "MEAN (macro)" if not incomplete_classes else "MEAN (macro,part.)"
    mcells = [f"{statistics.mean(macro[k]['iou']):.3f} "
              f"{statistics.mean(macro[k]['hit'])*100:4.0f}%" for k in kinds]
    print(f"{label:<16}{mcells[0]:>18}{mcells[1]:>18}{mcells[2]:>18}")
    if incomplete_classes:
        print(f"  (MEAN excludes N/A class(es): {', '.join(incomplete_classes)})")

    # ---- good-image false-positive rate (the metric AOI cares about most) ----
    good_dir = test_root / "good"
    good_files = sorted(good_dir.glob("*.png"))
    if args.limit:
        good_files = good_files[: args.limit]
    fpr_missing = False
    if good_files:
        fp = {k: 0 for k in kinds}
        good_inspected = 0
        good_align_fail = 0
        for f in good_files:
            img = cv2.imread(str(f))
            if img is None:                     # P2: unreadable -> hard fail
                print(f"Error: UNREADABLE good image: {f}", file=sys.stderr)
                return 1
            r = inspect(img, ref, dnn_threshold=args.dnn_threshold)
            if not r.aligned_ok:                # exclude from the FPR denominator
                good_align_fail += 1
                continue
            good_inspected += 1
            if r.classic.mask.any():
                fp["classic"] += 1
            if r.dnn_mask.any():
                fp["dnn"] += 1
            if r.fused.mask.any():
                fp["fused"] += 1
        n = good_inspected
        align_fail += good_align_fail
        align_total += len(good_files)
        fpc = ([f"{fp[k]}/{n} = {fp[k]/n*100:4.0f}%" for k in kinds] if n
               else ["n/a"] * len(kinds))
        print(f"\nGood-part FALSE-POSITIVE (flagged a defect on a good part; lower=better):")
        print(f"  [CLASSIC] {fpc[0]}   [OpenCV5-DNN] {fpc[1]}   FUSED {fpc[2]}")
        if n == 0:
            fpr_missing = True   # all good parts alignment-failed -> no FPR
    else:
        # P2: FPR is the core AOI metric — its absence makes the eval incomplete.
        fpr_missing = True
        print("\nGood-part FALSE-POSITIVE: N/A — no good test images "
              f"({good_dir} empty/missing).")

    # ---- alignment-failure rate, reported separately (not mixed into IoU/FPR) ----
    pct = (align_fail / align_total * 100) if align_total else 0.0
    print(f"\n[CLASSIC] alignment-failure rate: {align_fail}/{align_total} = {pct:.1f}% "
          f"(excluded from IoU and FPR above)")
    incomplete = bool(incomplete_classes) or fpr_missing
    if incomplete:
        reasons = []
        if incomplete_classes:
            reasons.append(f"{len(incomplete_classes)} class(es) with no inspectable "
                           f"image ({', '.join(incomplete_classes)})")
        if fpr_missing:
            reasons.append("no good-part FPR (the core AOI metric)")
        print(f"INCOMPLETE: {'; '.join(reasons)}; results are partial.")
        return 1                                # nonzero so automation notices
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
