# AOI Defect — hybrid surface-defect inspection (CPU-only, OpenCV 5)

Industrial **AOI** (Automated Optical Inspection) on a single part image, combining
two clearly-separated halves:

- **`[CLASSIC]`** — traditional OpenCV **imgproc**: align the part to a golden
  template, difference it with a per-pixel adaptive threshold, clean up
  morphologically, and flag suspect regions. No training, fully explainable.
- **`[OpenCV5-DNN]`** — the rewritten **OpenCV 5 DNN engine**: a DINOv2 backbone
  run through `cv2.dnn` builds a memory bank of *normal* patch features, then
  scores each test patch's distance to normal → an anomaly heatmap (PatchCore
  style, learns only from good parts).
- **FUSED** — union of both, every region tagged by which half found it.

> **Traditional vs new is labeled everywhere** — in logs (`[CLASSIC]` /
> `[OpenCV5-DNN]` prefixes with `[imgproc]` / `[DINOv2 @ cv2.dnn]` suffixes), in
> module names/docstrings, and in output colors (red=classic, blue=dnn, green=both).

Dataset: **MVTec AD** `capsule` (good parts + 5 defect types + ground-truth masks).
All CPU, no PyTorch.

| FUSED crack (green = both halves agreed) | `[OpenCV5-DNN]` scratch heatmap (classic=0) |
|---|---|
| ![fused](docs/example_fused_crack.png) | ![dnn](docs/example_dnn_scratch.png) |

Green = found by **both** halves, red = `[CLASSIC]` only, blue = `[OpenCV5-DNN]` only.

## Why hybrid? (measured on MVTec capsule)

Defect localization — **macro-average** IoU / hit-rate vs ground truth (per-class
means averaged equally; DNN threshold = **held-out** good-part p95 = 0.202,
calibrated at build time and stored in the reference):

| class | `[CLASSIC]` | `[OpenCV5-DNN]` | **FUSED** |
|-------|:---:|:---:|:---:|
| crack | 0.214 / 70% | 0.243 / 87% | 0.238 / 91% |
| poke | 0.147 / 38% | 0.192 / 76% | 0.216 / 81% |
| squeeze | 0.165 / 95% | 0.314 / 95% | 0.327 / 100% |
| scratch | **0.000 / 0%** | 0.319 / 87% | 0.276 / 87% |
| faulty_imprint | 0.000 / 0% | 0.102 / 45% | 0.087 / 45% |
| **MEAN (macro)** | 0.105 / 41% | **0.234 / 78%** | 0.229 / 81% |

The two halves are **complementary**: classic differencing nails structural,
high-contrast defects (crack/squeeze) and is fully explainable, but scores **0**
on faint scratches and on the naturally-varying printed imprint; the DNN anomaly
map recovers those (scratch 0.00 → 0.32). FUSED gets the best **hit-rate** and the
best IoU on structural defects; on macro-IoU the DNN half can edge out FUSED
(the union also unions false positives) — `evaluate.py` prints all three so you
judge, nothing is assumed.

**False-alarm rate matters more in AOI than recall** — `evaluate.py` also reports
it on good parts (lower = better):

| | `[CLASSIC]` | `[OpenCV5-DNN]` | FUSED |
|---|:---:|:---:|:---:|
| good-part false-positive @ p95 thr | 35% | 26% | 48% |
| good-part false-positive @ p99 thr | 35% | **0%** | 35% |

This is the real engineering trade-off, stated honestly: the threshold is
calibrated on **held-out** good parts (not the ones in the memory bank — otherwise
self-matching makes it optimistically low), yet test-set good parts still vary
enough that p95-on-good gives **26%** DNN false-positives, not 5%. At p99 the DNN
half drops to 0% (recall roughly halves). The classic half alone false-positives
on 35% of good capsules, so FUSED's high false-alarm is mostly classic's. **Tune
`--dnn-percentile` (build) / `--dnn-threshold` (run) per line.** Numbers are
capsule-specific and need re-calibration elsewhere.

## 1. Requirements

- **OpenCV 5** with the DNN module (local build `D:\opencv5`; override
  `AOI_OPENCV_ROOT`). Used by *both* halves.
- Python 3.10+, `numpy`, `huggingface_hub` (download only).

```bash
pip install -r requirements.txt
python -c "from aoidet.cv_loader import cv2; print(cv2.__version__)"   # 5.0.0
```

## 2. Get data + model

```bash
pip install -U huggingface_hub
python tools/download_data.py                       # MVTec capsule -> data/capsule
(cd ../dino-detect && python tools/download_model.py)   # DINOv2 backbone for the DNN half
```

## 3. Usage

```bash
# 1) build the reference from good parts (median template + per-pixel std +
#    DNN memory bank + held-out-calibrated threshold). --limit 40 reproduces the
#    bundle behind the numbers above; all build params are stored in reference.npz.
python build_reference.py --category data/capsule --limit 40

# 2) inspect a part  -> fused overlay + classic mask + dnn heatmap + report.json
python inspect_part.py data/capsule/test/scratch/000.png
python inspect_part.py data/capsule/test --batch        # recurses; mirrors subdirs under --out-dir
python inspect_part.py part.png --dnn-threshold 0.30    # override calibrated threshold
python inspect_part.py part.png --no-dnn                # classic-only ([CLASSIC])

# 3) evaluate the whole category (CLASSIC vs OpenCV5-DNN vs FUSED, IoU + hit% + FP-rate)
python evaluate.py --category data/capsule

# tests (no dataset / DINOv2 model needed; builds a synthetic dataset on the fly)
python tests/test_regression.py        # built-in runner, no pytest required
# python -m pytest tests/              # also works IF pytest is installed
```

A part that cannot be aligned to the template is reported `ALIGNMENT_FAILED` and
**not** inspected (a misaligned part would otherwise difference as one huge
spurious defect) — important for real-line diagnostics.

Outputs (`outputs/`): `<name>_fused.png` (colored by source), `<name>_classic_mask.png`,
`<name>_dnn_heat.png`, `<name>_report.json` (verdict, per-region box + `found_by`).

The DNN anomaly threshold is **calibrated at build time** (`--dnn-percentile`,
default good-part p95) and stored in `reference.npz`, so it's reproducible and
travels with the reference. Build the classic half only: `build_reference.py --no-dnn`.
A reference with a DNN bank but no model available **errors by default** (pass
`--no-dnn` to opt into classic-only) — it never silently degrades.

## 4. Architecture

```
build_reference.py            golden template (median) + per-pixel std + DNN memory bank
inspect_part.py               single-image / batch hybrid inspection CLI
evaluate.py                   dataset metrics: CLASSIC vs OpenCV5-DNN vs FUSED
aoidet/
  cv_loader.py                cv2 from the local OpenCV 5 build
  align.py        [CLASSIC]     ECC / ORB alignment to the golden template (imgproc)
  classic.py      [CLASSIC]     adaptive-threshold difference + morphology -> regions
  dnn_anomaly.py  [OpenCV5-DNN] DINOv2 patch memory bank + anomaly heatmap (cv2.dnn)
  fusion.py                     union + per-region source tagging + colored overlay
  pipeline.py                   orchestrates both halves + fusion (shared by CLIs)
  config.py                     default asset paths (env-overridable)
tools/
  download_data.py            fetch an MVTec category
```

### Pipeline

1. **`[CLASSIC]` align** (imgproc): ECC (euclidean), ORB+homography fallback.
2. **`[CLASSIC]` difference**: `|aligned − template|` vs an *adaptive* per-pixel
   threshold `k·std + floor` (std learned from good parts → the printed imprint,
   which varies normally, needs a bigger deviation to flag) → morphology → boxes.
3. **`[OpenCV5-DNN]` anomaly**: DINOv2 (via `cv2.dnn`) patch features → distance to
   the normal memory bank → 16×16 anomaly grid → upsampled heatmap → threshold.
4. **Fuse**: union; tag each connected region `classic` / `dnn` / `both`.
5. **Evaluate**: IoU + hit-rate vs MVTec ground-truth masks.

### Notes

- CPU only. The `Targets are not supported by the new graph engine` line is the
  OpenCV 5 DNN engine being explicit about CPU target selection — harmless.
- The DNN half reuses `dino-detect`'s DINOv2 ONNX (already verified on cv2.dnn).
- Capsule print defects (`faulty_imprint`) remain the hardest case — expected,
  since the imprint is exactly the region with the most normal variation.
```
