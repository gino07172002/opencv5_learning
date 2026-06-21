"""BiRefNet background-removal segmenter (CPU, onnxruntime).

Runs a BiRefNet ONNX model and returns a soft foreground (alpha) map at the
original image size, plus helpers for a binary mask, a darkened-background
cutout, and a transparent RGBA image.

I/O (onnx-community/BiRefNet*-ONNX):
    input  : pixel_values [1,3,1024,1024] f32, RGB, ImageNet-normalized
    output : [1,1,1024,1024] logits -> sigmoid -> alpha in [0,1]

Preprocessing: resize to 1024x1024, BGR->RGB, /255, ImageNet mean/std, NCHW.
A finiteness guard rejects non-finite model output (the failure mode seen when
this model is mis-run, e.g. under cv2.dnn).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .cv_loader import cv2

INPUT_SIZE = 1024
IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


@dataclass
class BgResult:
    alpha: np.ndarray             # (H, W) float32 in [0,1], original image size
    threshold: float
    image_shape: tuple[int, int]  # (H, W)

    @property
    def mask(self) -> np.ndarray:
        return self.alpha > self.threshold

    @property
    def coverage(self) -> float:
        return float(self.mask.mean()) if self.alpha.size else 0.0

    @property
    def found(self) -> bool:
        return bool(self.mask.any())

    def explain(self) -> str:
        if not self.found:
            return (f"no foreground found (max alpha {float(self.alpha.max()):.2f} "
                    f"< threshold {self.threshold:.2f})")
        return (f"foreground: coverage {self.coverage * 100:.1f}%, "
                f"max alpha {float(self.alpha.max()):.2f}")


class BiRefNetSegmenter:
    """BiRefNet matting model on onnxruntime (CPU)."""

    def __init__(self, model_path: str | Path):
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise FileNotFoundError(
                f"BiRefNet ONNX model not found: {self.model_path}\n"
                "Run tools/download_model.py (see README)."
            )
        try:
            import onnxruntime as ort
        except ImportError as exc:  # pragma: no cover
            raise ImportError(
                "onnxruntime is required for BiRefNet (this tool does NOT use "
                "cv2.dnn — see README). pip install onnxruntime"
            ) from exc
        self.sess = ort.InferenceSession(
            str(self.model_path), providers=["CPUExecutionProvider"]
        )
        self.input_name = self.sess.get_inputs()[0].name

    def _preprocess(self, img_bgr: np.ndarray) -> np.ndarray:
        r = cv2.resize(img_bgr, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(r, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        rgb = (rgb - IMAGENET_MEAN) / IMAGENET_STD
        return np.transpose(rgb, (2, 0, 1))[None].astype(np.float32)

    def segment(
        self, img_bgr: np.ndarray, threshold: float = 0.5, feather: int = 0
    ) -> BgResult:
        if img_bgr is None or img_bgr.size == 0:
            raise ValueError("empty image passed to BiRefNet segmenter")
        h, w = img_bgr.shape[:2]
        out = self.sess.run(None, {self.input_name: self._preprocess(img_bgr)})[0]
        logits = np.asarray(out, dtype=np.float32).reshape(INPUT_SIZE, INPUT_SIZE)
        # Guard: a correctly-running BiRefNet outputs logits ~[-30, 30]. Garbage
        # (NaN/Inf or absurd magnitudes) means the model ran wrong — refuse rather
        # than emit a bogus matte.
        if not np.all(np.isfinite(logits)):
            raise ValueError("BiRefNet output is non-finite — model ran incorrectly.")
        if np.abs(logits).max() > 1e4:
            raise ValueError(f"BiRefNet output magnitude is implausible "
                             f"(max |logit|={np.abs(logits).max():.1e}); model ran wrong.")
        alpha = 1.0 / (1.0 + np.exp(-logits))
        alpha = cv2.resize(alpha.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
        alpha = np.clip(alpha, 0.0, 1.0)
        if feather and feather >= 3:
            k = feather | 1
            alpha = cv2.GaussianBlur(alpha, (k, k), 0)
        return BgResult(alpha=alpha, threshold=threshold, image_shape=(h, w))

    def segment_path(self, path: str | Path, **kw) -> BgResult:
        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"Failed to read image: {path}")
        return self.segment(img, **kw)


# --------------------------------------------------------------------------- #
#  Output renderers
# --------------------------------------------------------------------------- #
def mask_png(res: BgResult) -> np.ndarray:
    return (res.mask.astype(np.uint8)) * 255


def cutout(img_bgr: np.ndarray, res: BgResult, bg_dim: float = 0.12) -> np.ndarray:
    out = img_bgr.astype(np.float32)
    m = res.alpha[..., None]
    out = out * m + out * (1 - m) * bg_dim
    return np.clip(out, 0, 255).astype(np.uint8)


def cutout_rgba(img_bgr: np.ndarray, res: BgResult, soft: bool = True) -> np.ndarray:
    alpha = res.alpha if soft else res.mask.astype(np.float32)
    a = np.clip(alpha * 255, 0, 255).astype(np.uint8)
    bgra = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2BGRA)
    bgra[:, :, 3] = a
    return bgra
