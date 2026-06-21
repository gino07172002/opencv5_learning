"""ISNet anime-seg foreground matte (reused model) via OpenCV 5 cv2.dnn.

Used only as a *refinement*: SAM gives per-instance masks, but its box prompt
can leak onto background near the box edges. Intersecting each instance with the
anime foreground drops that background bleed while keeping character pixels.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .cv_loader import cv2

INPUT_SIZE = 1024


class AnimeForeground:
    def __init__(self, model_path: str | Path):
        if not Path(model_path).is_file():
            raise FileNotFoundError(
                f"anime-seg ONNX not found: {model_path}\n"
                "Get it via ../anime-seg-detect/tools/download_model.py"
            )
        self.net = cv2.dnn.readNetFromONNX(str(model_path))
        try:
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        except cv2.error:
            pass

    def probability(self, img_bgr: np.ndarray) -> np.ndarray:
        """(H, W) float32 in [0,1]; 1 = character foreground, original size."""
        h, w = img_bgr.shape[:2]
        resized = cv2.resize(img_bgr, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.transpose(rgb, (2, 0, 1))[None].astype(np.float32)
        self.net.setInput(blob)
        out = np.asarray(self.net.forward("mask"), dtype=np.float32).reshape(
            INPUT_SIZE, INPUT_SIZE)
        prob = cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR)
        return np.clip(prob, 0.0, 1.0)
