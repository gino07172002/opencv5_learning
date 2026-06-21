# aoi-defect — Review Summary (for Codex / code review)

## Review response (closeout round 2 — all findings addressed)
| # | Finding | Fix |
|---|---------|-----|
| P1 | NaN ROI → `astype(bool)` True → silently changes inspected region | `_validate_bundle` requires ROI **finite** and **exactly {0,1}** before use. |
| P2 | int64 template (finite, in-range) loaded then crashed in `cvtColor` | template dtype must be **uint8 exactly** (no longer a range-only check). |
| P2 | Unreadable non-first training image was skipped → exit 0 | `build_reference.py` now **fails nonzero with UNREADABLE + path** on any unreadable training image, matching the evaluate/first-image contract. |
| P3 | Not covered | +4 tests (NaN ROI, non-binary ROI, int64 template, build-unreadable-nonzero) → **34 tests**. |

## Review response (closeout round — all findings addressed)
| # | Finding | Fix |
|---|---------|-----|
| P1 | NaN in DNN memory → all-NaN cosine → silent PASS | `_verify_binding` now rejects a **non-finite** bank and **zero-norm rows**; `inspect()` also asserts the **anomaly map is finite** post-inference. |
| P1 | Stored threshold only checked `>= 0` (1.1/2.0 loaded) | `_validate_bundle` now runs the full `validate_threshold()` (finite + in [0,1]) on the **stored** threshold, same as the CLI override. |
| P2 | Template only shape-checked (NaN float template crashed in OpenCV) | schema validates the template (finiteness/range here; tightened to **uint8-only** in closeout round 2). |
| P2 | Unreadable dataset image → `None` into `cv2.resize` traceback | `build_reference.py` and `evaluate.py` null-check every `imread`; report **UNREADABLE** + path and exit nonzero (build fails on any unreadable training image — see closeout round 2). |
| P2 | Missing good test set still exited 0 (no FPR) | `evaluate.py` marks the run **INCOMPLETE** and returns nonzero when the core good-part FPR can't be computed. |
| P3 | Tests didn't cover these | added 5: NaN memory, zero-norm row, stored threshold > 1, NaN template, corrupt PNG in evaluate, missing good set → **30 tests total**. |

## Review response (round 4 — all findings addressed)
| # | Finding | Fix |
|---|---------|-----|
| P1 | Non-finite `--dnn-threshold` (nan/inf) silently PASSed defects | `validate_threshold()` (finite + in [0,1]) enforced in `inspect()` AND at both CLIs' arg parse → clean error, nonzero exit. |
| P1 | Good count not re-checked after alignment (AssertionError crash) | `build_reference.py` re-validates `n_used >= min_needed` post-alignment and exits cleanly with the failure count (no AssertionError). |
| P1 | A wholly alignment-failed class vanished from macro (still exit 0) | `evaluate.py` prints the class as **N/A**, labels the run `MEAN (macro,part.)`, lists excluded classes, prints `INCOMPLETE`, and returns **nonzero**. |
| P1 | Only DNN binding verified; classic schema unchecked | `_validate_bundle()` checks template/gray_med/gray_std/roi/size **shapes, finiteness, and values** (rejects (1,1) ROI broadcast, NaN std, all-zero/all-one ROI, size mismatch, negative threshold) — run on every load. |
| P2 | Tests were partly hollow | rewrote/added to **24 tests**: corrupt-bundle schema rejection (4), nan/inf threshold rejection at CLI+inspect, evaluate all-fail→incomplete+nonzero (via `AOI_FORCE_ALIGN_FAIL`), batch nonzero exit on align-fail, **median-vs-mean baseline proof under outliers**, size/subsample validation, real subprocess runs throughout. |
| P2 | `--size` / `--dnn-subsample` unvalidated (raw tracebacks) | validated up front (`--size>=16`, `--dnn-subsample>=1`). |
| P2 | `cv2.imwrite` return ignored | wrapped in `_imwrite` that raises `OSError`; `main` catches it → nonzero exit (disk-full / perms surfaced). |
| P3 | README batch still said `<class>__<file>` | now "mirrors subdirs under --out-dir". |

Also hardened `Reference.load` to read the npz into memory and **close the handle**
(was leaking handles / blocking deletion on Windows).

## Review response (round 3 — all findings addressed)
| # | Finding | Fix |
|---|---------|-----|
| P1 | Alignment failures polluted metrics (counted as 0-IoU / true-negative) | `evaluate.py` checks `r.aligned_ok`: align-failed parts are **excluded** from IoU/hit and from the good-part FPR denominator, and reported as a separate **alignment-failure rate** line. |
| P1 | Held-out split lied on tiny sets (`--limit 1` reused the image; `--limit 0` crashed) | up-front validation of `--limit`/`--calib-holdout`/`--dnn-percentile`; requires ≥ `MIN_GOOD_FOR_DNN` parts for a **strictly disjoint, non-empty** split (removed the `or aligned_good` fallback); `--limit 0` now means "use all". Covered by tests. |
| P1 | Reference not bound to its model (a same-dim model loaded silently) | build stores **model SHA-256 + feat_dim**; `Reference.load` calls `_verify_binding` → rejects a mismatched SHA, a feat_dim≠bank-width, a bad bank shape, or a non-finite threshold. Tested with a real swapped model. |
| P2 | CLI returned 0 on ALIGNMENT_FAILED / unreadable | `process()` returns a status; `main` exits **2** for ALIGNMENT_FAILED/UNREADABLE (single and batch), so automation sees failure. |
| P2 | Tests were "fake green" (uniform 200, no real run) | rewrote `tests/` (13 tests): a **synthetic dataset with distinct content** (a wrong baseline would now fail localization), real subprocess runs of build/inspect/evaluate, the disjoint split, batch collision across subdirs, model-SHA + feat_dim rejection, alignment-failure exclusion. |
| P2 | Batch names not universally collision-free (`__` flatten) | batch now **mirrors the relative subdirectory structure** under `--out-dir`, collision-free for any layout. |
| P3 | Doc drift (averaging / `--limit 50` / threshold 0.187 / pytest) | build docstring says median + `--limit 40`; threshold note says held-out p95 = 0.202; README test command leads with the no-pytest runner. |

## Review response (round 2 — all findings addressed)
| # | Finding | Fix |
|---|---------|-----|
| P1 | Recursive batch overwrote outputs (132 imgs → 23 stems) | `inspect_part.py --batch` derives a collision-free stem from the path relative to the batch root (`<class>__<file>`); `process(stem=...)`. |
| P1 | Classic-only bundle still loaded under `require_dnn=True` (my round-1 fix missed the no-bank branch) | `Reference.load` gate rewritten: `require_dnn` now errors for **either** cause — no bank, or bank present but model missing. Covered by tests. |
| P2 | Threshold self-match bias (calibrated on the bank's own images) | good parts split into **memory set** + **held-out calibration set** (`--calib-holdout`, default 0.3); threshold = held-out p95. Value moved 0.187 → **0.202**, and good-FPR honesty improved (see below). |
| P2 | Docs couldn't rebuild the artifact (`--limit` default 50 vs bundle's 40) | default is now `--limit 40`; **all build params stored** in `reference.npz` (`build_params` JSON). |
| P2 | Inference align failure had no status | `align()` returns `(img, ok)`; on failure `inspect` skips detection and returns `aligned_ok=False`; CLI prints `ALIGNMENT_FAILED` (not a defect). |
| P2 | No automated tests | added `tests/test_regression.py` (11 tests): DNN gate (both branches), `--no-dnn` force, bundle schema, median baseline, alignment-failure flag, fusion source tags, overlap render color, macro-vs-micro, OpenCV5 enforcement. Runs with or without pytest. |
| P3 | Doc drift: "fusion ≥ each" / `inspect.py` / LOC | evaluate docstring corrected (DNN macro-IoU can exceed fusion); `pipeline.py` says `inspect_part.py`; LOC updated (~1200 + ~215 tests). |

## Review response (round 1 — all findings addressed)
| # | Finding | Fix |
|---|---------|-----|
| P1 | Align failure still added to reference | `build_reference.py` now checks `ok` and **skips** failed samples (logs how many); only aligned parts enter template/std/DNN bank. |
| P1 | DNN missing silently degrades | `Reference.load(require_dnn=True)` **raises** when the bundle has a DNN bank but the model is absent; `--no-dnn` (`use_dnn=False`) is the only way to get classic-only, and it now truly forces it. |
| P1 | `0.265` not reproducible | `build_reference.py` computes the good-part anomaly **p95 (configurable `--dnn-percentile`)** and stores `dnn_threshold` in `reference.npz`; CLIs use the stored value (override with `--dnn-threshold`). Recalibrated value: **0.187**. |
| P2 | Baseline was mean, not median | `build_reference.py` builds a **median** color template; `gray_med` (per-pixel median) is now the actual diff baseline, passed through `pipeline.inspect` → `classic.detect(template_gray=...)`. |
| P2 | MEAN mixed weightings | `evaluate.py` MEAN is now **macro-average** for *both* IoU and hit-rate (per-class means averaged equally), labeled `MEAN (macro)`. |
| P2 | README batch example processed 0 | `inspect_part.py --batch` now **recurses** (`rglob`) and errors if no images found; README example updated. |
| P2 | No good-image false-positive rate | `evaluate.py` now reports **good-part false-positive %** per half (the AOI-critical metric). |
| P2 | OpenCV 5 not enforced | `cv_loader.require_opencv5()` asserts major≥5; called in `DinoAnomaly.__init__` so the `[OpenCV5-DNN]` half refuses to run on a 4.x fallback wheel. |
| nit | `inspect_part.py` docstring said `inspect.py` | fixed + documented the stdlib-collision reason. |

Re-verified end-to-end after fixes (this environment's python works; the
reviewer's was a WindowsApps stub). Numbers below are the **post-fix** results.

---


## What this is
Hybrid industrial **AOI** (Automated Optical Inspection) for surface defects on a
single part image. Built to (a) be industrially realistic and (b) exercise
**OpenCV 5** specifically, on **CPU only, no PyTorch**. Dataset: MVTec AD
`capsule` (good train parts + 5 defect types + ground-truth masks).

Design constraint from the user, honored throughout: **every part is explicitly
labeled traditional vs OpenCV-5-new** — in logs (`[CLASSIC] … [imgproc]` vs
`[OpenCV5-DNN] … [DINOv2 @ cv2.dnn]`), in module docstrings, and in output colors
(red = classic, blue = dnn, green = both).

## Architecture (~1520 Python LOC + ~530 LOC tests (34 tests), all under aoi-defect/)
```
build_reference.py   golden template (per-pixel median) + per-pixel std map + DNN memory bank -> reference.npz
inspect_part.py      single/batch hybrid inspection CLI (fused overlay + masks + report.json)
evaluate.py          dataset metrics, 3-way: [CLASSIC] vs [OpenCV5-DNN] vs FUSED (IoU + hit%)
aoidet/
  cv_loader.py       imports cv2 from the local OpenCV 5 build (D:\opencv5), env-overridable
  align.py        [CLASSIC]     ECC (euclidean) align, ORB+homography fallback
  classic.py      [CLASSIC]     adaptive per-pixel-threshold difference + morphology -> regions
  dnn_anomaly.py  [OpenCV5-DNN] DINOv2 via cv2.dnn -> normal patch memory bank -> anomaly heatmap
  fusion.py                     union of both masks; tag each region classic/dnn/both; colored render
  pipeline.py                   orchestration shared by inspect_part.py and evaluate.py
  config.py                     default asset paths
tools/download_data.py          fetch an MVTec category
```

## The two halves (intentionally separate, complementary)
- **[CLASSIC]** — pure OpenCV imgproc, no learning. Align to a golden template,
  then threshold `|img − template|` against an **adaptive per-pixel threshold
  `k·std + floor`**, where `std` is the per-pixel normal variation learned from
  good parts. This adaptive step is the key fix: a global Otsu threshold
  false-alarmed on the printed "500" imprint (it varies normally part-to-part);
  the std map lets naturally-varying regions tolerate larger deviations.
- **[OpenCV5-DNN]** — PatchCore-style anomaly detection using a DINOv2 backbone
  **run through the rewritten OpenCV 5 `cv2.dnn` ONNX engine**. Builds a memory
  bank of normal patch features from good parts; anomaly = `1 − max cosine` to the
  bank. Learns only from good parts (no defect labels).
- **FUSED** — logical union, each connected region tagged by which half found it.

## Results (MVTec capsule; macro-average IoU / hit-rate; held-out p95 thr=0.202)
| class | [CLASSIC] | [OpenCV5-DNN] | FUSED |
|-------|:---:|:---:|:---:|
| crack | 0.214 / 70% | 0.243 / 87% | 0.238 / 91% |
| poke | 0.147 / 38% | 0.192 / 76% | 0.216 / 81% |
| squeeze | 0.165 / 95% | 0.314 / 95% | 0.327 / 100% |
| scratch | 0.000 / 0% | 0.319 / 87% | 0.276 / 87% |
| faulty_imprint | 0.000 / 0% | 0.102 / 45% | 0.087 / 45% |
| **MEAN (macro)** | **0.105 / 41%** | **0.234 / 78%** | **0.229 / 81%** |

Good-part false-positive rate (lower=better): [CLASSIC] 35%, [OpenCV5-DNN] 26%,
FUSED 48% at p95; at p99 the DNN half drops to **0%** (recall halves). Note the
**held-out** calibration (round-2 fix) made the threshold higher (0.187→0.202) and
exposed that p95-on-good still yields 26% FPR in the wild — the honest version of
the recall-vs-false-alarm trade-off, tunable via `--dnn-percentile`/`--dnn-threshold`.

Takeaway: the halves are complementary — classic is strong/explainable on
structural defects but scores 0 on faint scratches and the imprint; the DNN half
recovers those (scratch 0 → 0.32 IoU, 87% hit). Note the classic half alone
false-positives on 35% of *good* capsules — so the honest story is "DNN improves
recall a lot; fusion's high false-alarm comes mostly from classic differencing."

## OpenCV 5 specifics exercised
- The **new `cv2.dnn` ONNX graph engine** loads & runs DINOv2 on CPU (the
  `Targets are not supported by the new graph engine` log line is that engine).
- `cv2.findTransformECC`, `connectedComponentsWithStats`, Otsu, morphology,
  `applyColorMap` for the classic half.
- Probed but not used here (available on this build for future demos):
  `ArucoDetector`/`CharucoDetector`/`QRCodeDetectorAruco`, `BarcodeDetector`,
  `FaceDetectorYN`/`FaceRecognizerSF`, `TextDetectionModel_DB`. Not built:
  contrib, G-API. CUDA device count = 0 (CPU build).

## Notable decisions / gotchas (worth reviewer attention)
1. **`inspect_part.py`, not `inspect.py`** — a file named `inspect.py` shadows the
   Python stdlib `inspect`, which numpy imports internally → circular-import crash.
   Hit this during testing; renamed.
2. **Adaptive vs global threshold** — global Otsu was abandoned because of imprint
   false-alarms; the per-pixel std map (stored in the reference bundle) is the fix.
3. **DNN threshold is calibrated at build & stored** in `reference.npz`
   (**held-out** good-part p95 = **0.202**; `--dnn-percentile`/`--calib-holdout` to
   change). Not hard-coded; CLIs read it from the bundle, `--dnn-threshold` overrides.
4. **Reuses dino-detect's DINOv2 ONNX** rather than re-downloading; path is
   env/flag-overridable via `config.DEFAULT_DINO_MODEL`.
5. **Reference bundle** (`reference.npz`) is one self-describing artifact: median
   template + gray_med + gray_std + roi + dnn_memory + dnn_threshold + dnn_feat_dim
   + dnn_model_sha256 + build_params (JSON of every build flag).

## Suggested review focus
- `aoidet/classic.py::detect` — adaptive threshold + ROI edge erosion logic.
- `aoidet/dnn_anomaly.py` — preprocessing (224/ImageNet/NCHW) and memory-bank
  subsampling/cosine scoring.
- `aoidet/fusion.py::render` — now colors pixels directly from the two source
  masks (both→green / classic→red / dnn→blue), so overlapping boxes color
  correctly (the earlier box-fill nit is fixed).
- Generalization: thresholds tuned on capsule; other MVTec categories (or real
  lines) would need re-calibration — `--no-dnn`, `--dnn-threshold`, `k_std`,
  `--limit` are the knobs.

## How to reproduce
```bash
pip install -r requirements.txt
python tools/download_data.py
(cd ../dino-detect && python tools/download_model.py)
python build_reference.py --category data/capsule
python inspect_part.py data/capsule/test/scratch/000.png
python evaluate.py --category data/capsule
```
Limitations are stated honestly in README (faulty_imprint is the hardest; numbers
are capsule-specific). Not production-hardened; it's a demonstrator of the hybrid
approach on OpenCV 5.
