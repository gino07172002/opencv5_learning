"""Anime character segmenter backed by OpenCV 5 ``cv2.dnn`` (CPU-only).

Runs the ISNet anime-segmentation ONNX model and returns a soft foreground
(character) probability map at the original image size, plus helpers to make a
binary mask, a darkened-background cutout, and a transparent RGBA image.

ONNX I/O (skytnt/anime-seg, isnetis.onnx):
    input  : [1, 3, 1024, 1024] f32, RGB, scaled to [0, 1]
    output : "mask" [1, 1, 1024, 1024] f32 in [0, 1]  (1 = character)

This segments *all* characters together as one foreground; it does not separate
individuals or genders.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .cv_loader import cv2

INPUT_SIZE = 1024


@dataclass
class SegResult:
    prob: np.ndarray              # (H, W) float32 in [0,1], original image size
    threshold: float
    image_shape: tuple[int, int]  # (H, W)

    @property
    def mask(self) -> np.ndarray:
        """Boolean foreground mask at the chosen threshold."""
        return self.prob > self.threshold

    @property
    def coverage(self) -> float:
        return float(self.mask.mean()) if self.prob.size else 0.0

    @property
    def found(self) -> bool:
        return bool(self.mask.any())

    def explain(self) -> str:
        if not self.found:
            return (f"no character found "
                    f"(max prob {float(self.prob.max()):.2f} < threshold {self.threshold:.2f})")
        return (f"character foreground: coverage {self.coverage * 100:.1f}%, "
                f"max prob {float(self.prob.max()):.2f}")


class AnimeSegmenter:
    """Wraps the ISNet anime-seg ONNX model loaded through ``cv2.dnn``."""

    OUTPUT_NAME = "mask"

    def __init__(self, model_path: str | Path):
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise FileNotFoundError(
                f"anime-seg ONNX model not found: {self.model_path}\n"
                "Run tools/download_model.py (see README)."
            )
        self.net = cv2.dnn.readNetFromONNX(str(self.model_path))
        try:
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        except cv2.error:
            pass

    def _preprocess(self, img_bgr: np.ndarray) -> np.ndarray:
        resized = cv2.resize(img_bgr, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        return np.transpose(rgb, (2, 0, 1))[None].astype(np.float32)

    def segment(
        self,
        img_bgr: np.ndarray,
        threshold: float = 0.5,
        feather: int = 0,
    ) -> SegResult:
        """Return a :class:`SegResult` for ``img_bgr``.

        ``feather`` (odd kernel size, 0 = off) softly blurs the probability map
        edges before thresholding, for cleaner cutouts.
        """
        h, w = img_bgr.shape[:2]
        self.net.setInput(self._preprocess(img_bgr))
        out = np.asarray(self.net.forward(self.OUTPUT_NAME), dtype=np.float32).reshape(
            INPUT_SIZE, INPUT_SIZE
        )
        prob = cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR)
        prob = np.clip(prob, 0.0, 1.0)
        if feather and feather >= 3:
            k = feather | 1
            prob = cv2.GaussianBlur(prob, (k, k), 0)
        return SegResult(prob=prob, threshold=threshold, image_shape=(h, w))

    def segment_path(self, path: str | Path, **kw) -> SegResult:
        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"Failed to read image: {path}")
        return self.segment(img, **kw)


# --------------------------------------------------------------------------- #
#  Output renderers                                                            #
# --------------------------------------------------------------------------- #
def mask_png(res: SegResult) -> np.ndarray:
    """uint8 0/255 single-channel mask."""
    return (res.mask.astype(np.uint8)) * 255


def cutout(img_bgr: np.ndarray, res: SegResult, bg_dim: float = 0.15) -> np.ndarray:
    """Keep the character, darken the background (BGR uint8)."""
    out = img_bgr.astype(np.float32)
    m = res.prob[..., None]
    out = out * m + out * (1 - m) * bg_dim
    return np.clip(out, 0, 255).astype(np.uint8)


def cutout_rgba(img_bgr: np.ndarray, res: SegResult, soft: bool = True) -> np.ndarray:
    """Transparent-background RGBA (uint8): alpha from the character probability."""
    bgr = img_bgr
    alpha = (res.prob if soft else res.mask.astype(np.float32))
    a = np.clip(alpha * 255, 0, 255).astype(np.uint8)
    bgra = cv2.cvtColor(bgr, cv2.COLOR_BGR2BGRA)
    bgra[:, :, 3] = a
    return bgra


def overlay(img_bgr: np.ndarray, res: SegResult, alpha: float = 0.5) -> np.ndarray:
    """Green-tint the character region over the original (for quick inspection)."""
    out = img_bgr.copy()
    tint = img_bgr.copy()
    tint[res.mask] = (0, 200, 0)
    cv2.addWeighted(tint, alpha, out, 1 - alpha, 0, dst=out)
    return out
