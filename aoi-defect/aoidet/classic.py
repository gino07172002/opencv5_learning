"""[CLASSIC] Difference-based defect detection (OpenCV imgproc, no learning).

Given a part aligned to a golden template, classic AOI:
  1. blur both slightly (suppress sensor noise / sub-pixel misalignment),
  2. absolute difference,
  3. restrict to the part region (template mask) to ignore the background,
  4. threshold (Otsu or fixed) + morphology to clean specks and close gaps,
  5. connected components -> suspect boxes.

Fully explainable; every step is a standard imgproc operation.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .align import to_gray
from .cv_loader import cv2

TAG = "[CLASSIC]"


@dataclass
class ClassicResult:
    diff: np.ndarray              # (H,W) uint8 abs-difference (part region only)
    mask: np.ndarray             # (H,W) bool suspect mask
    boxes: list[tuple[int, int, int, int]] = field(default_factory=list)

    @property
    def defect_area(self) -> int:
        return int(self.mask.sum())

    @property
    def found(self) -> bool:
        return bool(self.mask.any())


def part_mask(reference: np.ndarray, bg_is_bright: bool = True) -> np.ndarray:
    """Segment the part from the (bright) background of the golden template."""
    g = to_gray(reference)
    # Otsu split; part is the darker side on a bright background.
    _, th = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    part = (th == 0) if bg_is_bright else (th == 255)
    part = part.astype(np.uint8)
    # fill holes / smooth the part region
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    part = cv2.morphologyEx(part, cv2.MORPH_CLOSE, k)
    part = cv2.morphologyEx(part, cv2.MORPH_OPEN, k)
    return part.astype(bool)


def detect(
    aligned: np.ndarray,
    template: np.ndarray,
    roi: np.ndarray | None = None,
    gray_std: np.ndarray | None = None,
    template_gray: np.ndarray | None = None,
    blur: int = 5,
    k_std: float = 3.0,
    floor: int = 15,
    min_area: int = 40,
    verbose: bool = False,
) -> ClassicResult:
    """Detect defects as differences from the template (both already aligned).

    The difference baseline is ``template_gray`` when given (the per-pixel MEDIAN
    gray template stored in the reference) — this is the documented baseline.
    Otherwise it falls back to graying ``template``.

    If ``gray_std`` (per-pixel normal variation from the reference) is given, the
    threshold is *adaptive*: ``k_std * std + floor`` per pixel — so naturally
    varying regions (e.g. a printed imprint) need a bigger deviation to flag,
    which kills the imprint false-alarms a global threshold produces.
    """
    g_a = to_gray(aligned).astype(np.float32)
    g_t = (template_gray.astype(np.float32) if template_gray is not None
           else to_gray(template).astype(np.float32))
    if blur and blur >= 3:
        kk = blur | 1
        g_a = cv2.GaussianBlur(g_a, (kk, kk), 0)
        g_t = cv2.GaussianBlur(g_t, (kk, kk), 0)

    difff = np.abs(g_a - g_t)
    diff = np.clip(difff, 0, 255).astype(np.uint8)
    if roi is not None:
        diff = diff * roi.astype(np.uint8)

    if gray_std is not None:
        thr_map = k_std * gray_std + floor                 # adaptive per pixel
        binm = (difff > thr_map).astype(np.uint8)
        t_desc = f"adaptive {k_std:.1f}*std+{floor} [per-pixel/imgproc]"
    else:
        vals = diff[roi] if roi is not None else diff.reshape(-1)
        t, _ = cv2.threshold(vals.reshape(-1, 1).astype(np.uint8), 0, 255,
                             cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        t = max(int(t), 18)
        binm = (diff > t).astype(np.uint8)
        t_desc = f"Otsu={t} [global/imgproc]"
    if roi is not None:
        binm = binm * roi.astype(np.uint8)

    # Erode the ROI edge so alignment seams along the part border aren't flagged.
    if roi is not None:
        er = cv2.erode(roi.astype(np.uint8),
                       cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
        binm = binm * er

    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    binm = cv2.morphologyEx(binm, cv2.MORPH_OPEN, k)
    binm = cv2.morphologyEx(binm, cv2.MORPH_CLOSE,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))

    n, lab, stats, _ = cv2.connectedComponentsWithStats(binm, connectivity=8)
    boxes = []
    clean = np.zeros_like(binm)
    for i in range(1, n):
        area = stats[i, cv2.CC_STAT_AREA]
        if area >= min_area:
            x, y = stats[i, cv2.CC_STAT_LEFT], stats[i, cv2.CC_STAT_TOP]
            w, h = stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT]
            boxes.append((x, y, w, h))
            clean[lab == i] = 1
    boxes.sort(key=lambda b: b[2] * b[3], reverse=True)
    if verbose:
        print(f"{TAG} diff threshold={t_desc}, "
              f"{len(boxes)} suspect region(s), area={int(clean.sum())}px")
    return ClassicResult(diff=diff, mask=clean.astype(bool), boxes=boxes)
