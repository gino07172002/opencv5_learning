"""CLIP image encoder backed by OpenCV 5 ``cv2.dnn`` (CPU-only).

Loads a CLIP *image* encoder exported to ONNX and produces L2-normalized
embedding vectors suitable for cosine-similarity search.

The preprocessing matches the reference OpenAI CLIP pipeline:
    * resize the shorter side to 224 (bicubic)
    * center-crop to 224x224
    * convert BGR->RGB, scale to [0, 1]
    * normalize with CLIP mean/std
    * layout as NCHW float32
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .cv_loader import cv2

# OpenAI CLIP normalization constants (RGB order).
CLIP_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
CLIP_STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
DEFAULT_INPUT_SIZE = 224


def _resize_center_crop(img_bgr: np.ndarray, size: int) -> np.ndarray:
    """Resize shorter side to ``size`` (bicubic) then center-crop to size x size."""
    h, w = img_bgr.shape[:2]
    if h == 0 or w == 0:
        raise ValueError("Empty image passed to preprocessing.")

    scale = size / min(h, w)
    new_w = max(size, int(round(w * scale)))
    new_h = max(size, int(round(h * scale)))
    resized = cv2.resize(img_bgr, (new_w, new_h), interpolation=cv2.INTER_CUBIC)

    x0 = (new_w - size) // 2
    y0 = (new_h - size) // 2
    return resized[y0 : y0 + size, x0 : x0 + size]


def preprocess(img_bgr: np.ndarray, size: int = DEFAULT_INPUT_SIZE) -> np.ndarray:
    """Convert a BGR uint8 image into a CLIP NCHW float32 blob of shape (1,3,size,size)."""
    cropped = _resize_center_crop(img_bgr, size)
    rgb = cv2.cvtColor(cropped, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    rgb = (rgb - CLIP_MEAN) / CLIP_STD
    chw = np.transpose(rgb, (2, 0, 1))  # HWC -> CHW
    return np.expand_dims(chw, axis=0).astype(np.float32)


def l2_normalize(vectors: np.ndarray, axis: int = -1, eps: float = 1e-12) -> np.ndarray:
    """Return ``vectors`` scaled to unit L2 norm along ``axis``."""
    norm = np.linalg.norm(vectors, axis=axis, keepdims=True)
    return vectors / np.maximum(norm, eps)


class ClipImageEncoder:
    """Wraps a CLIP image-encoder ONNX model loaded through ``cv2.dnn``."""

    # Xenova/clip-vit-base-patch32 ONNX I/O names.
    INPUT_NAME = "pixel_values"
    OUTPUT_NAME = "image_embeds"

    def __init__(self, model_path: str | Path, input_size: int = DEFAULT_INPUT_SIZE):
        self.model_path = Path(model_path)
        self.input_size = input_size
        if not self.model_path.is_file():
            raise FileNotFoundError(
                f"Image encoder ONNX model not found: {self.model_path}\n"
                "See README for how to export/obtain a CLIP image encoder."
            )
        self.net = cv2.dnn.readNetFromONNX(str(self.model_path))
        # Force CPU backend explicitly (project requirement: CPU-only).
        # OpenCV 5's new graph engine may not honor target selection; ignore if so.
        try:
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        except cv2.error:
            pass
        self._embed_dim: int | None = None

    @property
    def embed_dim(self) -> int | None:
        return self._embed_dim

    def encode_blob(self, blob: np.ndarray) -> np.ndarray:
        """Run inference on a preprocessed NCHW blob, returning a normalized embedding."""
        self.net.setInput(blob, self.INPUT_NAME)
        out = self.net.forward(self.OUTPUT_NAME)
        out = np.asarray(out, dtype=np.float32).reshape(out.shape[0], -1)
        self._embed_dim = out.shape[1]
        return l2_normalize(out, axis=1)

    def encode_image(self, img_bgr: np.ndarray) -> np.ndarray:
        """Encode a single BGR image into a 1-D normalized embedding vector."""
        blob = preprocess(img_bgr, self.input_size)
        return self.encode_blob(blob)[0]

    def encode_path(self, image_path: str | Path) -> np.ndarray:
        """Read an image file and encode it. Returns a 1-D normalized embedding."""
        img = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"Failed to read image: {image_path}")
        return self.encode_image(img)
