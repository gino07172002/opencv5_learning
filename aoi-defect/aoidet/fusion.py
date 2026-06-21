"""Fuse the [CLASSIC] and [OpenCV5-DNN] halves into a final defect map.

Each half has complementary strengths (verified on MVTec capsule):
  [CLASSIC]     strong on structural, high-contrast defects (crack/squeeze/poke),
                fast and fully explainable; weak on faint scratches / print.
  [OpenCV5-DNN] catches low-contrast / textural anomalies the difference misses
                (e.g. scratch 0.00 -> 0.67 IoU).

Fusion = union of both detections (logical OR), but every connected region is
tagged with which half(s) found it, so the result stays interpretable: you can
see whether a defect was caught by classic differencing, by the DNN anomaly map,
or both.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .cv_loader import cv2


@dataclass
class FusedRegion:
    box: tuple[int, int, int, int]   # x, y, w, h
    area: int
    source: str                      # "classic" | "dnn" | "both"


@dataclass
class FusionResult:
    mask: np.ndarray                 # (H,W) bool final defect mask
    classic_mask: np.ndarray         # (H,W) bool from [CLASSIC]
    dnn_mask: np.ndarray             # (H,W) bool from [OpenCV5-DNN]
    regions: list[FusedRegion] = field(default_factory=list)

    @property
    def is_defective(self) -> bool:
        return bool(self.mask.any())

    @property
    def defect_area(self) -> int:
        return int(self.mask.sum())

    def source_counts(self) -> dict[str, int]:
        out = {"classic": 0, "dnn": 0, "both": 0}
        for r in self.regions:
            out[r.source] += 1
        return out


def fuse(
    classic_mask: np.ndarray,
    dnn_mask: np.ndarray,
    min_area: int = 40,
) -> FusionResult:
    """Union the two masks; tag each region by which half(s) produced it."""
    cm = classic_mask.astype(bool)
    dm = dnn_mask.astype(bool)
    union = (cm | dm).astype(np.uint8)

    n, lab, stats, _ = cv2.connectedComponentsWithStats(union, connectivity=8)
    regions: list[FusedRegion] = []
    final = np.zeros_like(union)
    for i in range(1, n):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area < min_area:
            continue
        comp = lab == i
        in_c = bool((comp & cm).any())
        in_d = bool((comp & dm).any())
        source = "both" if (in_c and in_d) else ("classic" if in_c else "dnn")
        x, y = int(stats[i, cv2.CC_STAT_LEFT]), int(stats[i, cv2.CC_STAT_TOP])
        w, h = int(stats[i, cv2.CC_STAT_WIDTH]), int(stats[i, cv2.CC_STAT_HEIGHT])
        regions.append(FusedRegion((x, y, w, h), area, source))
        final[comp] = 1
    regions.sort(key=lambda r: r.area, reverse=True)
    return FusionResult(
        mask=final.astype(bool), classic_mask=cm, dnn_mask=dm, regions=regions
    )


# Source -> BGR color for the labeled overlay.
SOURCE_COLOR = {
    "classic": (0, 0, 255),    # red   = traditional imgproc
    "dnn": (255, 128, 0),      # blue  = OpenCV5 DNN anomaly
    "both": (0, 200, 0),       # green = both agreed
}


def render(img_bgr: np.ndarray, res: FusionResult, alpha: float = 0.45) -> np.ndarray:
    """Overlay the fused mask, colored by which half found each pixel.

    Pixel coloring is exact (derived from the two source masks directly), so it is
    correct even where region boxes overlap: both→green, classic-only→red,
    dnn-only→blue. Boxes/labels use the per-region source from fusion.
    """
    out = img_bgr.copy()
    tint = img_bgr.copy()
    final = res.mask
    both = res.classic_mask & res.dnn_mask & final
    classic_only = res.classic_mask & ~res.dnn_mask & final
    dnn_only = res.dnn_mask & ~res.classic_mask & final
    tint[classic_only] = SOURCE_COLOR["classic"]
    tint[dnn_only] = SOURCE_COLOR["dnn"]
    tint[both] = SOURCE_COLOR["both"]
    cv2.addWeighted(tint, alpha, out, 1 - alpha, 0, dst=out)
    for r in res.regions:
        x, y, w, h = r.box
        col = SOURCE_COLOR[r.source]
        cv2.rectangle(out, (x, y), (x + w, y + h), col, 2)
        cv2.putText(out, r.source, (x, max(12, y - 4)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 1, cv2.LINE_AA)
    return out
