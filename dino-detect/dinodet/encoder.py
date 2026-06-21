"""DINOv2 patch-feature encoder backed by OpenCV 5 ``cv2.dnn`` (CPU-only).

Runs a DINOv2 ONNX vision encoder and returns the spatial grid of patch feature
vectors (plus the CLS token). These self-supervised features are not tied to any
label set, which is exactly what enables example-based matching.

ONNX I/O (onnx-community/dinov2-small):
    input  : pixel_values [1,3,224,224] f32
    output : last_hidden_state [1, 1 + N*N, 384]   (token 0 = CLS, rest = patches)

Preprocessing (per preprocessor_config.json): resize shortest side to 256
(bicubic), center-crop 224, BGR->RGB, scale to [0,1], ImageNet mean/std, NCHW.
With patch_size=14 and a 224 crop, the grid is 16x16 patches.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .cv_loader import cv2

RESIZE_SHORT = 256
CROP = 224
PATCH = 14
GRID = CROP // PATCH  # 16
IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


@dataclass
class PatchFeatures:
    """DINOv2 features for one image."""

    cls: np.ndarray            # (D,) global CLS feature
    patches: np.ndarray        # (G, G, D) per-patch features
    grid: int                  # G
    # The 224x224 crop's placement in the original image, so patch coords can be
    # mapped back: crop_box = (x0, y0, side) in original-image pixels.
    crop_box: tuple[int, int, int]
    orig_shape: tuple[int, int]  # (H, W) of the original image


def _resize_center_crop(img_bgr: np.ndarray) -> tuple[np.ndarray, tuple[int, int, int]]:
    """Resize shortest side to 256, center-crop 224. Returns (crop, crop_box-in-resized)."""
    h, w = img_bgr.shape[:2]
    s = RESIZE_SHORT / min(h, w)
    new_w, new_h = int(round(w * s)), int(round(h * s))
    resized = cv2.resize(img_bgr, (new_w, new_h), interpolation=cv2.INTER_CUBIC)
    x0 = (new_w - CROP) // 2
    y0 = (new_h - CROP) // 2
    crop = resized[y0:y0 + CROP, x0:x0 + CROP]
    return crop, (x0, y0, s)


class DinoEncoder:
    """Wraps a DINOv2 ONNX model loaded through ``cv2.dnn``."""

    def __init__(self, model_path: str | Path):
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise FileNotFoundError(
                f"DINOv2 ONNX model not found: {self.model_path}\n"
                "Run tools/download_model.py (see README)."
            )
        self.net = cv2.dnn.readNetFromONNX(str(self.model_path))
        try:
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        except cv2.error:
            pass

    def encode(self, img_bgr: np.ndarray) -> PatchFeatures:
        h, w = img_bgr.shape[:2]
        crop, (cx0, cy0, scale) = _resize_center_crop(img_bgr)
        rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        rgb = (rgb - IMAGENET_MEAN) / IMAGENET_STD
        blob = np.transpose(rgb, (2, 0, 1))[None].astype(np.float32)

        self.net.setInput(blob)
        out = np.asarray(self.net.forward(), dtype=np.float32)[0]  # (1+G*G, D)
        cls = out[0]
        n_patches = out.shape[0] - 1
        g = int(round(n_patches ** 0.5))
        patches = out[1:].reshape(g, g, -1)

        # Map the 224 crop back to original-image pixels: crop in resized space
        # was (cx0, cy0, 224); divide by scale to get original coords.
        crop_box = (int(cx0 / scale), int(cy0 / scale), int(CROP / scale))
        return PatchFeatures(
            cls=cls, patches=patches, grid=g, crop_box=crop_box, orig_shape=(h, w)
        )

    def encode_path(self, path: str | Path) -> PatchFeatures:
        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"Failed to read image: {path}")
        return self.encode(img)
