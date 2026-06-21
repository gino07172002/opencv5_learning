"""CCIP anime-character-identity embedder (CPU, onnxruntime).

Produces a 768-D identity feature per character crop. CCIP is trained so the
same character (across pose/outfit/art-style) lands close in feature space and
different characters land far apart, with a calibrated decision threshold.

Why onnxruntime and not cv2.dnn: CCIP's caformer backbone uses a LayerNorm form
that OpenCV 5's cv2.dnn cannot run (bias rank mismatch). onnxruntime executes it
on CPU with no PyTorch. Image preprocessing still uses cv2 (from cv_loader).

Distance: ``d = 1 - cosine``. Same character when ``d < threshold`` (the model's
own metrics.json threshold, ~0.178 for caformer-24).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .cv_loader import cv2

INPUT_SIZE = 384
IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
DEFAULT_THRESHOLD = 0.178


def cosine_distance(a: np.ndarray, b: np.ndarray) -> float:
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    if denom < 1e-8:
        return 1.0
    return float(1.0 - np.dot(a, b) / denom)


class CcipEmbedder:
    """CCIP feature extractor backed by onnxruntime (CPU)."""

    def __init__(self, model_path: str | Path, metrics_path: str | Path | None = None):
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise FileNotFoundError(
                f"CCIP ONNX not found: {self.model_path}\n"
                "Run tools/download_model.py (see README)."
            )
        try:
            import onnxruntime as ort
        except ImportError as exc:  # pragma: no cover
            raise ImportError(
                "onnxruntime is required for the CCIP character embedder.\n"
                "pip install onnxruntime"
            ) from exc
        self.sess = ort.InferenceSession(
            str(self.model_path), providers=["CPUExecutionProvider"]
        )
        self.input_name = self.sess.get_inputs()[0].name

        self.threshold = DEFAULT_THRESHOLD
        if metrics_path and Path(metrics_path).is_file():
            try:
                self.threshold = float(json.load(open(metrics_path))["threshold"])
            except Exception:  # noqa: BLE001
                pass

    def _preprocess(self, img_bgr: np.ndarray) -> np.ndarray:
        r = cv2.resize(img_bgr, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(r, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        rgb = (rgb - IMAGENET_MEAN) / IMAGENET_STD
        return np.transpose(rgb, (2, 0, 1))[None].astype(np.float32)

    def embed(self, img_bgr: np.ndarray) -> np.ndarray:
        """Return a 768-D identity feature for a character crop."""
        if img_bgr.size == 0:
            raise ValueError("Empty crop passed to CCIP embedder.")
        out = self.sess.run(None, {self.input_name: self._preprocess(img_bgr)})[0]
        return np.asarray(out, dtype=np.float32).reshape(-1)

    def embed_path(self, path: str | Path) -> np.ndarray:
        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"Failed to read image: {path}")
        return self.embed(img)
