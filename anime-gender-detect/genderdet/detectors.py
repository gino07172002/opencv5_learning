"""YOLOv8 detectors (anime person & face) via OpenCV 5 ``cv2.dnn`` (CPU-only).

Both deepghs detectors are single-class YOLOv8 models with identical I/O, so one
class handles both. Output is ``[1, 5, N]`` = (cx, cy, w, h, conf) per anchor;
we transpose, threshold, and run NMS, returning boxes in original-image pixels.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .cv_loader import cv2


@dataclass
class Box:
    x: int
    y: int
    w: int
    h: int
    score: float

    @property
    def xyxy(self) -> tuple[int, int, int, int]:
        return self.x, self.y, self.x + self.w, self.y + self.h

    @property
    def area(self) -> int:
        return max(0, self.w) * max(0, self.h)

    def center(self) -> tuple[int, int]:
        return self.x + self.w // 2, self.y + self.h // 2


def _letterbox(img: np.ndarray, size: int) -> tuple[np.ndarray, float]:
    h, w = img.shape[:2]
    scale = min(size / h, size / w)
    nh, nw = int(round(h * scale)), int(round(w * scale))
    canvas = np.full((size, size, 3), 114, dtype=np.uint8)
    canvas[:nh, :nw] = cv2.resize(img, (nw, nh))
    return canvas, scale


class YoloDetector:
    """Single-class YOLOv8 detector loaded through ``cv2.dnn``."""

    def __init__(self, model_path: str | Path, input_size: int = 640):
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise FileNotFoundError(f"Detector ONNX not found: {self.model_path}")
        self.net = cv2.dnn.readNetFromONNX(str(self.model_path))
        try:
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        except cv2.error:
            pass
        self.input_size = input_size

    def detect(
        self, img_bgr: np.ndarray, conf: float = 0.3, iou: float = 0.5
    ) -> list[Box]:
        h, w = img_bgr.shape[:2]
        canvas, scale = _letterbox(img_bgr, self.input_size)
        blob = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        self.net.setInput(np.transpose(blob, (2, 0, 1))[None])
        out = np.asarray(self.net.forward())[0]
        # Accept either [5, N] or [N, 5].
        if out.shape[0] < out.shape[1]:
            out = out.T
        boxes: list[list[int]] = []
        scores: list[float] = []
        for row in out:
            cx, cy, bw, bh, score = row[:5]
            if score < conf:
                continue
            x = (cx - bw / 2) / scale
            y = (cy - bh / 2) / scale
            boxes.append([int(x), int(y), int(bw / scale), int(bh / scale)])
            scores.append(float(score))
        if not boxes:
            return []
        keep = cv2.dnn.NMSBoxes(boxes, scores, conf, iou)
        result = []
        for i in np.array(keep).flatten():
            bx, by, bw, bh = boxes[i]
            # clip to image
            bx, by = max(0, bx), max(0, by)
            bw, bh = min(w - bx, bw), min(h - by, bh)
            if bw > 0 and bh > 0:
                result.append(Box(bx, by, bw, bh, scores[i]))
        result.sort(key=lambda b: b.x)
        return result


def box_contains_center(outer: Box, inner: Box) -> bool:
    """True if ``inner``'s center lies within ``outer``."""
    cx, cy = inner.center()
    return outer.x <= cx <= outer.x + outer.w and outer.y <= cy <= outer.y + outer.h
