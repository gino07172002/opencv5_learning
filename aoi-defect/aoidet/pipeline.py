"""Hybrid inspection orchestration: load reference, run both halves, fuse.

Shared by inspect_part.py (single image) and evaluate.py (dataset metrics) so the
two stay in lock-step. Clearly keeps the [CLASSIC] and [OpenCV5-DNN] halves apart.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import align as A
from . import classic as C
from .cv_loader import cv2
from .dnn_anomaly import DinoAnomaly
from .fusion import FusionResult, fuse


def _validate_bundle(data) -> int:
    """Full schema validation of a reference bundle (classic half + invariants).

    Catches corrupt/incompatible artifacts that would otherwise load silently and
    poison detection: wrong-shaped or non-finite template/std maps, a degenerate
    or empty ROI, a size that disagrees with the array dimensions, etc. Returns
    the validated ``size``. Raises ValueError on any problem.
    """
    for key in ("template", "gray_med", "gray_std", "roi", "size"):
        if key not in data:
            raise ValueError(f"reference bundle missing required key: {key}")

    size_arr = data["size"]
    if size_arr.shape != (1,) or int(size_arr[0]) <= 0:
        raise ValueError(f"reference 'size' is invalid: {size_arr!r}")
    size = int(size_arr[0])

    template = data["template"]
    if template.shape != (size, size, 3):
        raise ValueError(f"template shape {template.shape} != ({size},{size},3)")
    # P2: require uint8 exactly. A finite, in-range int64/float template passes a
    # value check but then crashes deep in OpenCV (cvtColor/resize expect uint8).
    if template.dtype != np.uint8:
        raise ValueError(f"template dtype must be uint8, got {template.dtype}")

    for key in ("gray_med", "gray_std"):
        arr = data[key]
        if arr.shape != (size, size):
            raise ValueError(f"'{key}' shape {arr.shape} != ({size},{size})")
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"'{key}' contains non-finite values (NaN/Inf)")
    if np.any(data["gray_std"] < 0):
        raise ValueError("'gray_std' contains negative values")

    roi = data["roi"]
    if roi.shape != (size, size):
        raise ValueError(f"'roi' shape {roi.shape} != ({size},{size}) "
                         "(a (1,1) ROI would silently broadcast to the whole frame)")
    # P1: a NaN/float ROI would astype(bool) to True and silently change the
    # inspected region. Require finite values that are exactly {0, 1}.
    if not np.all(np.isfinite(roi)):
        raise ValueError("'roi' contains non-finite values (NaN/Inf)")
    if not np.all(np.isin(roi, (0, 1))):
        raise ValueError("'roi' must be binary {0,1}")
    roib = roi.astype(bool)
    if not roib.any():
        raise ValueError("'roi' is all-zero: the part region is empty")
    if roib.all():
        raise ValueError("'roi' is all-one: no background was segmented (suspicious)")

    if "dnn_threshold" in data:
        thr_arr = data["dnn_threshold"]
        if thr_arr.shape != (1,):
            raise ValueError(f"'dnn_threshold' has wrong shape: {thr_arr.shape}")
        # P1: same finite + in-range check as the CLI override (was only >= 0).
        validate_threshold(thr_arr[0], "stored dnn_threshold")
    return size


def validate_threshold(thr, name: str = "threshold",
                       lo: float = 0.0, hi: float = 1.0) -> float:
    """Validate a cosine-distance threshold: finite and in [lo, hi]."""
    try:
        t = float(thr)
    except (TypeError, ValueError):
        raise ValueError(f"{name} is not a number: {thr!r}")
    if not np.isfinite(t):
        raise ValueError(f"{name} must be finite, got {t}")
    if not (lo <= t <= hi):
        raise ValueError(f"{name} must be in [{lo}, {hi}], got {t}")
    return t


def _verify_binding(data, dnn_model: str, thr) -> None:
    """Verify the reference's stored DNN bindings match the model being loaded.

    Guards against a swapped model (even one with the same output dimension)
    silently producing meaningless cosine distances. Checks, when the info is
    present in the bundle: model SHA-256, feature dimension vs bank width, and a
    finite threshold. Older bundles without these keys load with a warning.
    """
    import hashlib

    bank = data["dnn_memory"]
    if bank.ndim != 2 or bank.shape[0] < 1 or bank.shape[1] < 1:
        raise ValueError(f"DNN memory bank has invalid shape {bank.shape}.")
    # P1: a single NaN/Inf in the bank makes every cosine NaN -> map never exceeds
    # the threshold -> defects silently PASS. Reject non-finite banks and rows
    # whose norm is ~0 (a zero row makes its normalized cosine meaningless).
    if not np.all(np.isfinite(bank)):
        raise ValueError("DNN memory bank contains non-finite values (NaN/Inf).")
    row_norms = np.linalg.norm(bank, axis=1)
    if np.any(row_norms < 1e-6):
        raise ValueError("DNN memory bank has zero-norm row(s) (degenerate features).")
    if thr is None or not np.isfinite(thr):
        raise ValueError(f"DNN threshold in reference is missing/non-finite ({thr}).")

    if "dnn_feat_dim" in data:
        feat_dim = int(data["dnn_feat_dim"][0])
        if feat_dim != bank.shape[1]:
            raise ValueError(f"Bundle feat_dim {feat_dim} != bank width {bank.shape[1]} "
                             "— corrupt reference.")
    if "dnn_model_sha256" in data:
        want = str(data["dnn_model_sha256"][0])
        got = hashlib.sha256(Path(dnn_model).read_bytes()).hexdigest()
        if got != want:
            raise ValueError(
                "DNN model does not match the one this reference was built with "
                f"(sha256 {got[:12]}… != {want[:12]}…). Use the original model, or "
                "rebuild the reference with this model.")
    else:
        print("[OpenCV5-DNN] warning: reference has no model binding (old bundle); "
              "cannot verify the DINOv2 model matches. Rebuild to enable the check.")


@dataclass
class Reference:
    template: np.ndarray         # color median template (viewable)
    gray_med: np.ndarray         # per-pixel MEDIAN gray = the diff baseline
    gray_std: np.ndarray
    roi: np.ndarray              # bool
    size: int
    dnn: DinoAnomaly | None      # None only when explicitly built --no-dnn
    dnn_threshold: float | None  # calibrated good-part percentile, from the bundle
    has_dnn_bank: bool           # bundle contains a DNN memory bank

    @classmethod
    def load(cls, path, dnn_model: str | None, require_dnn: bool = True,
             use_dnn: bool = True) -> "Reference":
        """Load the reference bundle.

        ``use_dnn=False`` forces classic-only (ignores the bank even if present).
        Otherwise, if the bundle has a DNN bank but the model is missing,
        ``require_dnn`` decides between raising (default) and silent classic-only.
        """
        # Load fully into memory and close the file handle (npz is a zip; leaving
        # it open blocks deletion on Windows and leaks handles in long runs).
        with np.load(path) as _npz:
            data = {k: _npz[k] for k in _npz.files}
        size = _validate_bundle(data)          # P1: full schema validation up front
        roi = data["roi"].astype(bool)
        has_bank = "dnn_memory" in data
        # The reference may predate the median fix; fall back to graying template.
        if "gray_med" in data:
            gray_med = data["gray_med"].astype(np.float32)
        else:
            gray_med = cv2.cvtColor(data["template"], cv2.COLOR_BGR2GRAY).astype(np.float32)
        thr = float(data["dnn_threshold"][0]) if "dnn_threshold" in data else None

        dnn = None
        if use_dnn:
            # require_dnn=True means "I expect a working DNN half". Refuse to
            # silently degrade for EITHER reason: no bank in the bundle, or the
            # model file is missing. Only --no-dnn (use_dnn=False) opts out.
            model_ok = bool(dnn_model) and Path(dnn_model).is_file()
            if not has_bank:
                if require_dnn:
                    raise FileNotFoundError(
                        "Reference has no DNN memory bank (built with --no-dnn). "
                        "Rebuild without --no-dnn, or pass --no-dnn here to run "
                        "classic-only explicitly.")
            elif not model_ok:
                if require_dnn:
                    raise FileNotFoundError(
                        f"Reference has a DNN memory bank but the DINOv2 model was "
                        f"not found ({dnn_model}). Pass --dnn-model, fetch it via "
                        f"dino-detect/tools/download_model.py, or pass --no-dnn to "
                        f"run classic-only explicitly.")
            else:
                # P1: verify the reference is bound to THIS model + bank shape,
                # so a swapped model (same output dim) can't silently produce
                # meaningless cosine distances.
                _verify_binding(data, dnn_model, thr)
                dnn = DinoAnomaly(dnn_model)
                dnn.set_memory(data["dnn_memory"])
        return cls(template=data["template"], gray_med=gray_med,
                   gray_std=data["gray_std"], roi=roi, size=size,
                   dnn=dnn, dnn_threshold=thr, has_dnn_bank=has_bank)


@dataclass
class InspectResult:
    aligned: np.ndarray
    classic: C.ClassicResult
    dnn_map: np.ndarray | None   # anomaly heatmap (size x size) or None
    dnn_mask: np.ndarray         # bool
    fused: FusionResult
    dnn_threshold: float
    aligned_ok: bool = True      # False -> ALIGNMENT_FAILED, not inspected


def inspect(
    img_bgr: np.ndarray,
    ref: Reference,
    dnn_threshold: float | None = None,
    k_std: float = 3.0,
    min_area: int = 40,
    verbose: bool = False,
) -> InspectResult:
    sz = ref.size
    img = cv2.resize(img_bgr, (sz, sz))
    # Threshold precedence: explicit arg > calibrated value in the reference.
    # P1: reject a non-finite / out-of-range override here too — a NaN/Inf would
    # make `> thr` always False and silently PASS every defect.
    if dnn_threshold is not None:
        thr = validate_threshold(dnn_threshold, "dnn_threshold")
    else:
        thr = ref.dnn_threshold
    # [CLASSIC] align first; if it fails, do NOT run detection (a misaligned part
    # differences as one huge spurious "defect"). Report ALIGNMENT_FAILED instead.
    aligned, aligned_ok = A.align(img, ref.template, verbose=verbose)
    if not aligned_ok:
        empty = np.zeros((sz, sz), bool)
        classic_empty = C.ClassicResult(diff=np.zeros((sz, sz), np.uint8),
                                        mask=empty, boxes=[])
        fused = fuse(empty, empty, min_area=min_area)
        return InspectResult(aligned, classic_empty, None, empty, fused,
                             thr if thr is not None else 0.0, aligned_ok=False)
    classic = C.detect(aligned, ref.template, roi=ref.roi, gray_std=ref.gray_std,
                       template_gray=ref.gray_med, k_std=k_std, min_area=min_area,
                       verbose=verbose)
    # [OpenCV5-DNN]
    if ref.dnn is not None:
        if thr is None:
            raise ValueError("No DNN threshold: reference lacks a calibrated value "
                             "and none was passed. Rebuild the reference or pass "
                             "--dnn-threshold.")
        dnn_map = ref.dnn.anomaly_map(aligned, (sz, sz))
        # P1: a non-finite anomaly map (NaN/Inf) would make `> thr` all-False and
        # silently PASS — refuse rather than emit a bogus verdict.
        if not np.all(np.isfinite(dnn_map)):
            raise ValueError("[OpenCV5-DNN] anomaly map has non-finite values; "
                             "the DNN model/bank is producing invalid features.")
        dnn_mask = (dnn_map > thr) & ref.roi
        if verbose:
            print(f"[OpenCV5-DNN] anomaly>thr({thr:.3f}) "
                  f"area={int(dnn_mask.sum())}px [DINOv2 @ cv2.dnn]")
    else:
        dnn_map = None
        dnn_mask = np.zeros((sz, sz), bool)
        if verbose:
            print("[OpenCV5-DNN] (classic-only: built/loaded without DNN)")
        thr = 0.0
    fused = fuse(classic.mask, dnn_mask, min_area=min_area)
    if verbose:
        sc = fused.source_counts()
        print(f"[FUSED] {len(fused.regions)} defect region(s): "
              f"classic={sc['classic']} dnn={sc['dnn']} both={sc['both']}")
    return InspectResult(aligned, classic, dnn_map, dnn_mask, fused, thr, aligned_ok=True)
