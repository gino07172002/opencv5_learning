#!/usr/bin/env python
"""Build the AOI reference bundle from good (normal) parts.

Produces one ``reference.npz`` holding both halves' assets:
  [CLASSIC]     a golden template — good samples aligned (ECC) and combined by
                per-pixel MEDIAN (outlier-robust) — plus a per-pixel std map and
                the part ROI mask.
  [OpenCV5-DNN] a normal-patch memory bank (DINOv2 via cv2.dnn) and a threshold
                calibrated on a HELD-OUT good split, bound to the model's SHA-256.
All build parameters are stored in the bundle for reproducibility.

    python build_reference.py --category data/capsule --limit 40
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from aoidet import config
from aoidet.align import align_ecc
from aoidet.classic import part_mask
from aoidet.cv_loader import cv2

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass

TAG = "[CLASSIC]"
TAG_DNN = "[OpenCV5-DNN]"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build AOI golden template from good parts.")
    ap.add_argument("--category", default=config.DEFAULT_CATEGORY_DIR,
                    help="MVTec category dir (expects train/good).")
    ap.add_argument("--limit", type=int, default=40,
                    help="How many good samples to use (template + DNN bank + calib).")
    ap.add_argument("--size", type=int, default=512, help="Working resolution.")
    ap.add_argument("--out", default=config.DEFAULT_REFERENCE)
    ap.add_argument("--no-dnn", action="store_true",
                    help="Skip the [OpenCV5-DNN] memory bank (classic half only).")
    ap.add_argument("--dnn-model", default=config.DEFAULT_DINO_MODEL)
    ap.add_argument("--dnn-subsample", type=int, default=4096)
    ap.add_argument("--dnn-percentile", type=float, default=95.0,
                    help="Percentile of held-out good-part anomaly scores used as threshold.")
    ap.add_argument("--calib-holdout", type=float, default=0.3,
                    help="Fraction of good parts held out (not in bank) for calibration.")
    args = ap.parse_args(argv)

    # ---- validate parameters up front (P1/P2: fail clearly, never tracebacks) --
    if args.limit < 0:
        print("Error: --limit must be >= 0 (0 means use all).", file=sys.stderr)
        return 1
    if args.size < 16:
        print("Error: --size must be >= 16.", file=sys.stderr)
        return 1
    if args.dnn_subsample < 1:
        print("Error: --dnn-subsample must be >= 1.", file=sys.stderr)
        return 1
    if not (0.0 < args.calib_holdout < 1.0):
        print("Error: --calib-holdout must be in (0, 1).", file=sys.stderr)
        return 1
    if not (0.0 < args.dnn_percentile <= 100.0):
        print("Error: --dnn-percentile must be in (0, 100].", file=sys.stderr)
        return 1
    # Smallest dataset that yields a non-empty, disjoint memory/calibration split.
    MIN_GOOD_FOR_DNN = 4
    if not args.no_dnn:
        need_calib = max(1, int(round(MIN_GOOD_FOR_DNN * args.calib_holdout)))
        if MIN_GOOD_FOR_DNN - need_calib < 1:
            MIN_GOOD_FOR_DNN = 5

    good_dir = Path(args.category) / "train" / "good"
    files = sorted(p for p in good_dir.iterdir()
                   if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".bmp"})
    if not files:
        print(f"Error: no good samples in {good_dir}", file=sys.stderr)
        return 1
    if args.limit:
        files = files[: args.limit]
    if not args.no_dnn and len(files) < MIN_GOOD_FOR_DNN:
        print(f"Error: need >= {MIN_GOOD_FOR_DNN} good samples to build a disjoint "
              f"memory/calibration split for the DNN half (got {len(files)}). "
              f"Use --no-dnn for a classic-only reference, or provide more parts.",
              file=sys.stderr)
        return 1
    sz = args.size

    def _read(path):
        im = cv2.imread(str(path))
        if im is None:
            return None
        return cv2.resize(im, (sz, sz))

    base = _read(files[0])
    if base is None:                                       # P2: clean, no traceback
        print(f"Error: UNREADABLE good sample: {files[0]}", file=sys.stderr)
        return 1
    # Keep per-sample ALIGNED stacks (color + gray). Only samples that actually
    # aligned are kept, so an alignment failure can't contaminate the reference.
    color_stack = [base.astype(np.float32)]
    aligned_good = [base]                                   # for the DNN bank
    gray_stack = [cv2.cvtColor(base, cv2.COLOR_BGR2GRAY).astype(np.float32)]
    n_skipped = 0
    print(f"{TAG} building golden template from {len(files)} good parts "
          f"(ECC align + per-pixel median) [imgproc]")
    for f in files[1:]:
        img = _read(f)
        if img is None:
            # P2: an unreadable training image means the dataset is compromised —
            # fail with a nonzero exit (same contract as evaluate / the first
            # image), rather than silently building a smaller reference.
            print(f"Error: UNREADABLE good sample: {f}", file=sys.stderr)
            return 1
        aligned, _, ok = align_ecc(img, base, motion=cv2.MOTION_EUCLIDEAN)
        if not ok:
            n_skipped += 1
            continue                                       # alignment failures excluded
        color_stack.append(aligned.astype(np.float32))
        aligned_good.append(aligned)
        gray_stack.append(cv2.cvtColor(aligned, cv2.COLOR_BGR2GRAY).astype(np.float32))
    n_used = len(aligned_good)
    if n_skipped:
        print(f"{TAG} skipped {n_skipped} sample(s) that failed ECC alignment "
              f"(excluded from reference) [imgproc]")
    # P1: after alignment, re-check we still have enough good parts. Otherwise the
    # template/std (and the disjoint DNN split) would be built from too few — fail
    # cleanly here instead of hitting an AssertionError deeper in the split.
    min_needed = 1 if args.no_dnn else MIN_GOOD_FOR_DNN
    if n_used < min_needed:
        print(f"{TAG} ERROR: only {n_used} good part(s) aligned successfully "
              f"(need >= {min_needed}{' for the DNN split' if not args.no_dnn else ''}). "
              f"{n_skipped} failed alignment. Aborting.", file=sys.stderr)
        return 1

    color_stack = np.array(color_stack)
    gray_stack = np.array(gray_stack)
    # Per-pixel MEDIAN is the baseline (sharper + outlier-robust). The gray median
    # is what detection actually differences against; the color median is just a
    # viewable template. std = per-pixel normal variation (high on print/edges) ->
    # drives the adaptive threshold so the "500" imprint doesn't false-alarm.
    gray_med = np.median(gray_stack, axis=0).astype(np.float32)
    gray_std = gray_stack.std(axis=0).astype(np.float32)
    template = np.median(color_stack, axis=0).astype(np.uint8)   # color view (median)

    roi = part_mask(template)
    print(f"{TAG} part ROI covers {roi.mean() * 100:.1f}% of the frame [Otsu+morphology]")
    print(f"{TAG} per-pixel normal variation: median std={np.median(gray_std):.1f}, "
          f"p95={np.percentile(gray_std, 95):.1f} (high on the imprint) [imgproc]")

    # All build parameters, stored in the bundle for reproducibility (P2).
    build_params = {
        "category": str(args.category),
        "limit": args.limit,
        "size": sz,
        "n_good_total": n_used,
        "n_skipped_align": n_skipped,
        "no_dnn": bool(args.no_dnn),
        "dnn_model": str(args.dnn_model),
        "dnn_subsample": args.dnn_subsample,
        "dnn_percentile": args.dnn_percentile,
        "calib_holdout": args.calib_holdout,
    }
    save_kw = dict(
        template=template,
        gray_med=gray_med,
        gray_std=gray_std,
        roi=roi.astype(np.uint8),
        size=np.array([sz]),
        n_good=np.array([n_used]),
        build_params=np.array([json.dumps(build_params)]),
    )

    # ---- [OpenCV5-DNN] memory bank + calibrated threshold ----
    if not args.no_dnn:
        if not Path(args.dnn_model).is_file():
            print(f"{TAG_DNN} ERROR: model not found ({args.dnn_model}).", file=sys.stderr)
            print(f"{TAG_DNN} Get it via dino-detect/tools/download_model.py, or pass "
                  "--no-dnn to build a classic-only reference.", file=sys.stderr)
            return 2                                        # P1: error, not silent skip
        import hashlib

        from aoidet.dnn_anomaly import DinoAnomaly

        # P1: split good parts into a MEMORY set and a held-out CALIBRATION set,
        # STRICTLY disjoint and both non-empty (validated by MIN_GOOD_FOR_DNN
        # above). No fallback that reuses images — that would reintroduce the
        # self-match bias the split exists to remove.
        n_total = len(aligned_good)
        n_calib = max(1, int(round(n_total * args.calib_holdout)))
        n_calib = min(n_calib, n_total - 1)                 # keep >=1 in memory
        calib_imgs = aligned_good[:n_calib]
        mem_imgs = aligned_good[n_calib:]
        assert calib_imgs and mem_imgs and n_calib < n_total, "split must be disjoint"
        print(f"{TAG_DNN} good-part split: {len(mem_imgs)} for memory bank, "
              f"{len(calib_imgs)} held out for threshold calibration "
              f"[disjoint, no self-match]")
        print(f"{TAG_DNN} building normal-patch memory bank "
              f"(DINOv2 loaded & run via cv2.dnn) ...")
        dnn = DinoAnomaly(args.dnn_model)
        bank = dnn.build_memory(mem_imgs, subsample=args.dnn_subsample, verbose=True)
        dnn.set_memory(bank)

        # Calibrate on the HELD-OUT good parts (not in the bank).
        roi_b = roi.astype(bool)
        good_scores = [float(dnn.anomaly_map(g, (sz, sz))[roi_b].max()) for g in calib_imgs]
        thr = float(np.percentile(good_scores, args.dnn_percentile))
        if not np.isfinite(thr):
            print(f"{TAG_DNN} ERROR: calibrated threshold is not finite ({thr}).",
                  file=sys.stderr)
            return 2

        # P1: bind the reference to the exact model that built it — store the
        # model's SHA-256 and the feature dimension so load-time can detect a
        # swapped/mismatched model instead of silently producing garbage cosine.
        model_sha = hashlib.sha256(Path(args.dnn_model).read_bytes()).hexdigest()
        save_kw["dnn_memory"] = bank.astype(np.float32)
        save_kw["dnn_threshold"] = np.array([thr])
        save_kw["dnn_percentile"] = np.array([args.dnn_percentile])
        save_kw["dnn_feat_dim"] = np.array([bank.shape[1]])
        save_kw["dnn_model_sha256"] = np.array([model_sha])
        print(f"{TAG_DNN} calibrated anomaly threshold = {thr:.3f} "
              f"(held-out good-part p{args.dnn_percentile:g}; "
              f"mean={np.mean(good_scores):.3f}, n={len(good_scores)}) [stored in reference]")
        print(f"{TAG_DNN} bound to model sha256={model_sha[:12]}…, feat_dim={bank.shape[1]} "
              f"[stored for load-time verification]")

    out = Path(args.out)
    np.savez_compressed(out, **save_kw)
    preview = out.with_name(out.stem + "_template.png")
    if not cv2.imwrite(str(preview), template):            # P3: check the write
        print(f"Error: failed to write preview template {preview} "
              "(disk full / permission / bad path?)", file=sys.stderr)
        return 1
    has_dnn = "dnn_memory" in save_kw
    print(f"{TAG} saved reference -> {out}  (median template + ROI, from {n_used} good parts)"
          + (f"\n{TAG_DNN} + memory bank + calibrated threshold included" if has_dnn else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
