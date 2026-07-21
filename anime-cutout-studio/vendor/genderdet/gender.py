"""Gender classification via the WD tagger (SmilingWolf/wd-vit-tagger-v3).

The tagger outputs ~10861 Danbooru tag probabilities. We read the gender-related
ones (``1girl``/``1boy``/``male_focus``/...) and reduce them to a female/male
score. Verified preprocessing: pad to square on white, resize to 448, RGB,
float32 in 0-255, NHWC layout (this ONNX takes [N, 448, 448, 3]).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .cv_loader import cv2

INPUT_SIZE = 448
FEMALE_TAGS = ("1girl", "2girls", "multiple_girls")
MALE_TAGS = ("1boy", "2boys", "multiple_boys", "male_focus")


@dataclass
class GenderScore:
    female: float
    male: float

    @property
    def label(self) -> str:
        return "female" if self.female >= self.male else "male"

    @property
    def confidence(self) -> float:
        """Margin-based confidence in [0,1]: how decisively one side wins."""
        s = self.female + self.male
        return abs(self.female - self.male) / s if s > 1e-6 else 0.0


class GenderClassifier:
    """WD-tagger gender head loaded through ``cv2.dnn``."""

    def __init__(self, model_path: str | Path, tags_csv: str | Path):
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise FileNotFoundError(f"WD tagger ONNX not found: {self.model_path}")
        tags_csv = Path(tags_csv)
        if not tags_csv.is_file():
            raise FileNotFoundError(f"WD tags csv not found: {tags_csv}")
        self.net = cv2.dnn.readNetFromONNX(str(self.model_path))
        try:
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        except cv2.error:
            pass
        with open(tags_csv, "r", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        idx = {r["name"]: i for i, r in enumerate(rows)}
        self.female_idx = [idx[t] for t in FEMALE_TAGS if t in idx]
        self.male_idx = [idx[t] for t in MALE_TAGS if t in idx]

    def _preprocess(self, crop_bgr: np.ndarray) -> np.ndarray:
        h, w = crop_bgr.shape[:2]
        s = INPUT_SIZE / max(h, w)
        nh, nw = int(round(h * s)), int(round(w * s))
        canvas = np.full((INPUT_SIZE, INPUT_SIZE, 3), 255, dtype=np.uint8)
        canvas[:nh, :nw] = cv2.resize(crop_bgr, (nw, nh))
        rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32)  # 0-255
        return rgb[None]  # NHWC

    def classify(self, crop_bgr: np.ndarray) -> GenderScore:
        if crop_bgr.size == 0:
            return GenderScore(0.0, 0.0)
        self.net.setInput(self._preprocess(crop_bgr))
        probs = np.asarray(self.net.forward())[0]
        female = float(max((probs[i] for i in self.female_idx), default=0.0))
        male = float(max((probs[i] for i in self.male_idx), default=0.0))
        return GenderScore(female=female, male=male)
