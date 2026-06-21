"""YOLOv8 anime person detector via OpenCV 5 ``cv2.dnn`` (CPU-only).

Used at query time to crop each character instance in a new image, so each crop
can be matched against the registered library. Same model/format as the sibling
anime-gender-detect project.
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


def expand_face(box: "Box", img_w: int, img_h: int,
                px_frac: float = 0.5, py_frac: float = 0.6) -> "Box":
    """Pad a face box to include hair (key for character identity)."""
    px, py = int(box.w * px_frac), int(box.h * py_frac)
    x0, y0 = max(0, box.x - px), max(0, box.y - py)
    x1, y1 = min(img_w, box.x + box.w + px), min(img_h, box.y + box.h + py)
    return Box(x0, y0, x1 - x0, y1 - y0, box.score)


class PersonDetector:
    def __init__(self, model_path: str | Path, input_size: int = 640):
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise FileNotFoundError(
                f"Person detector ONNX not found: {self.model_path}\n"
                "It ships with anime-gender-detect; see README."
            )
        self.net = cv2.dnn.readNetFromONNX(str(self.model_path))
        try:
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        except cv2.error:
            pass
        self.input_size = input_size

    def detect_faces(self, img_bgr: np.ndarray, conf: float = 0.25) -> list[Box]:
        """Alias for face models (same YOLOv8 format)."""
        return self.detect(img_bgr, conf=conf)

    def detect(self, img_bgr: np.ndarray, conf: float = 0.3, iou: float = 0.5) -> list[Box]:
        h, w = img_bgr.shape[:2]
        size = self.input_size
        scale = min(size / h, size / w)
        nh, nw = int(round(h * scale)), int(round(w * scale))
        canvas = np.full((size, size, 3), 114, np.uint8)
        canvas[:nh, :nw] = cv2.resize(img_bgr, (nw, nh))
        blob = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        self.net.setInput(np.transpose(blob, (2, 0, 1))[None])
        out = np.asarray(self.net.forward())[0]
        if out.shape[0] < out.shape[1]:
            out = out.T
        boxes, scores = [], []
        for row in out:
            cx, cy, bw, bh, sc = row[:5]
            if sc < conf:
                continue
            boxes.append([int((cx - bw / 2) / scale), int((cy - bh / 2) / scale),
                          int(bw / scale), int(bh / scale)])
            scores.append(float(sc))
        if not boxes:
            return []
        keep = cv2.dnn.NMSBoxes(boxes, scores, conf, iou)
        result = []
        for i in np.array(keep).flatten():
            bx, by, bw, bh = boxes[i]
            bx, by = max(0, bx), max(0, by)
            bw, bh = min(w - bx, bw), min(h - by, bh)
            if bw > 0 and bh > 0:
                result.append(Box(bx, by, bw, bh, scores[i]))
        result.sort(key=lambda b: b.x)
        return result
