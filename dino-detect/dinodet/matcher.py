"""Example-based matching: DINOv2 reference feature vs target patch grid.

Builds a reference vector from an example image (optionally restricted to a box
around the object of interest), then scores every patch of a target image by
cosine similarity, yielding a heatmap, a binary mask, bounding boxes, and a
one-line explanation.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .cv_loader import cv2
from .encoder import DinoEncoder, PatchFeatures


def _l2norm(v: np.ndarray, axis: int = -1, eps: float = 1e-12) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=axis, keepdims=True), eps)


def reference_vector(
    feats: PatchFeatures,
    box: tuple[int, int, int, int] | None = None,
) -> np.ndarray:
    """Build a unit reference vector from example features.

    If ``box`` (x, y, w, h in original-image pixels) is given, average only the
    patches whose centers fall inside the box (after mapping the box into the
    224 crop's patch grid). Otherwise average all patches (whole-image gist).
    """
    g = feats.grid
    patches = feats.patches  # (g, g, D)
    if box is None:
        ref = patches.reshape(-1, patches.shape[-1]).mean(0)
        return _l2norm(ref)

    # Map the box from original pixels -> resized -> crop -> patch grid.
    x, y, w, h = box
    cx0, cy0, side = feats.crop_box  # crop origin (orig px) and crop side (orig px)
    # Patch p (row r, col c) covers crop pixels [c*step, (c+1)*step) where
    # step = side / g in original pixels (the crop is `side` orig-px wide -> g patches).
    step = side / g
    # Box relative to crop origin:
    bx0 = x - cx0
    by0 = y - cy0
    bx1 = bx0 + w
    by1 = by0 + h
    c0 = max(0, int(np.floor(bx0 / step)))
    c1 = min(g, int(np.ceil(bx1 / step)))
    r0 = max(0, int(np.floor(by0 / step)))
    r1 = min(g, int(np.ceil(by1 / step)))
    if c1 <= c0 or r1 <= r0:
        # Box falls outside the crop; fall back to whole-image reference.
        ref = patches.reshape(-1, patches.shape[-1]).mean(0)
        return _l2norm(ref)
    region = patches[r0:r1, c0:c1].reshape(-1, patches.shape[-1])
    return _l2norm(region.mean(0))


@dataclass
class MatchResult:
    sim_grid: np.ndarray              # (g, g) raw cosine similarities
    sim_full: np.ndarray             # (H, W) upsampled, raw cosine
    mask: np.ndarray                 # (H, W) bool
    threshold: float
    boxes: list[tuple[int, int, int, int]] = field(default_factory=list)
    image_shape: tuple[int, int] = (0, 0)

    @property
    def peak(self) -> float:
        return float(self.sim_grid.max()) if self.sim_grid.size else 0.0

    @property
    def coverage(self) -> float:
        return float(self.mask.mean()) if self.mask.size else 0.0

    @property
    def found(self) -> bool:
        return bool(self.mask.any())

    @property
    def centroid(self) -> tuple[float, float] | None:
        ys, xs = np.where(self.mask)
        if len(xs) == 0:
            return None
        h, w = self.image_shape
        return (float(xs.mean()) / w, float(ys.mean()) / h)

    def explain(self) -> str:
        if not self.found:
            return (f"no region matches the example "
                    f"(peak cosine {self.peak:.2f} < threshold {self.threshold:.2f})")
        c = self.centroid
        loc = f"centroid ({c[0]:.2f}, {c[1]:.2f})" if c else ""
        return (f"matched the example: peak cosine {self.peak:.2f}, "
                f"coverage {self.coverage * 100:.1f}%, {len(self.boxes)} region(s), {loc}")


class ExampleMatcher:
    """One-shot visual matcher built on a :class:`DinoEncoder`."""

    def __init__(self, encoder: DinoEncoder):
        self.encoder = encoder

    def match(
        self,
        target_bgr: np.ndarray,
        reference: np.ndarray,
        threshold: float = 0.5,
        min_area_frac: float = 0.01,
        smooth: bool = True,
    ) -> MatchResult:
        """Score ``target_bgr`` patches against a unit ``reference`` vector.

        Because the feature grid is only ~16x16, the upsampled similarity is
        slightly blurred and the thresholded mask is morphologically closed so a
        single object yields one coherent region instead of scattered patches.
        """
        h, w = target_bgr.shape[:2]
        tf = self.encoder.encode(target_bgr)
        pn = _l2norm(tf.patches, axis=2)             # (g, g, D)
        sim_grid = pn @ reference                     # (g, g)
        sim_full = cv2.resize(sim_grid.astype(np.float32), (w, h),
                              interpolation=cv2.INTER_CUBIC)
        if smooth:
            k = max(3, (min(h, w) // 32) | 1)        # odd kernel ~3% of image
            sim_full = cv2.GaussianBlur(sim_full, (k, k), 0)

        mask = (sim_full > threshold).astype(np.uint8)
        if smooth and mask.any():
            # Close gaps then open away specks, so one object = one region.
            ksz = max(3, (min(h, w) // 24) | 1)
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksz, ksz))
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = mask.astype(bool)

        boxes = _mask_to_boxes(mask, min_area=int(min_area_frac * h * w))
        return MatchResult(
            sim_grid=sim_grid, sim_full=sim_full, mask=mask, threshold=threshold,
            boxes=boxes, image_shape=(h, w),
        )


def _mask_to_boxes(mask: np.ndarray, min_area: int = 0) -> list[tuple[int, int, int, int]]:
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL,
                                   cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for c in contours:
        x, y, bw, bh = cv2.boundingRect(c)
        if bw * bh >= min_area:
            boxes.append((x, y, bw, bh))
    boxes.sort(key=lambda b: b[2] * b[3], reverse=True)
    return boxes


# --------------------------------------------------------------------------- #
#  Visualization                                                               #
# --------------------------------------------------------------------------- #
def make_overlay(target_bgr: np.ndarray, res: MatchResult, alpha: float = 0.55,
                 draw_boxes: bool = True, vmax: float = 0.6) -> np.ndarray:
    """Heatmap overlay using *absolute* cosine, so color reflects how similar.

    Cosine in [0, vmax] maps to the JET colormap (red = most like the example);
    similarities at/below 0 stay blue. Only the matched region is tinted, so
    background isn't washed in misleading color.
    """
    s = np.clip(res.sim_full, 0.0, vmax) / vmax
    heat = cv2.applyColorMap((s * 255).astype(np.uint8), cv2.COLORMAP_JET)
    out = target_bgr.copy()
    # Blend the heatmap only where the mask is set; elsewhere keep the photo.
    m = res.mask
    if m.any():
        blended = cv2.addWeighted(target_bgr, 1 - alpha, heat, alpha, 0)
        out[m] = blended[m]
    if draw_boxes:
        for (x, y, bw, bh) in res.boxes:
            cv2.rectangle(out, (x, y), (x + bw, y + bh), (0, 255, 0), 2)
    return out


def mask_to_png(res: MatchResult) -> np.ndarray:
    return (res.mask.astype(np.uint8)) * 255
