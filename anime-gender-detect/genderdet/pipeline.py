"""Gender-detection pipeline: persons -> face-or-body crop -> gender label.

Strategy (robust to H-game / cropped art where faces are often missing):
  1. Detect character instances with the person detector (works without a face).
  2. Detect faces; associate each face with the person box it sits in.
  3. For each person, classify gender from the FACE crop if available (most
     reliable), else from the whole-body crop, flagged ``low_confidence``.
  4. If no persons are detected at all, fall back to faces alone, and if there
     are no faces either, classify the whole image as a single region.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .cv_loader import cv2
from .detectors import Box, YoloDetector, box_contains_center
from .gender import GenderClassifier, GenderScore


@dataclass
class CharacterResult:
    box: Box                      # person box (or face/whole-image box as fallback)
    gender: str                   # "female" | "male" | "unknown"
    score: GenderScore
    source: str                   # "face" | "body" | "image"
    low_confidence: bool
    face_box: Box | None = None


@dataclass
class DetectResult:
    characters: list[CharacterResult]
    image_shape: tuple[int, int]  # (H, W)

    def counts(self) -> dict[str, int]:
        out = {"female": 0, "male": 0, "unknown": 0}
        for c in self.characters:
            out[c.gender] = out.get(c.gender, 0) + 1
        return out

    def explain(self) -> list[str]:
        lines = []
        for i, c in enumerate(self.characters, 1):
            flag = " (low-confidence)" if c.low_confidence else ""
            lines.append(
                f"  #{i} {c.gender} [{c.source}] "
                f"F={c.score.female:.2f}/M={c.score.male:.2f}{flag} "
                f"box={c.box.xyxy}"
            )
        return lines


class GenderPipeline:
    def __init__(
        self,
        person: YoloDetector,
        face: YoloDetector,
        classifier: GenderClassifier,
        margin_low: float = 0.15,
    ):
        self.person = person
        self.face = face
        self.clf = classifier
        # If female/male scores are this close, mark low-confidence.
        self.margin_low = margin_low

    def _expand_face(self, fb: Box, w: int, h: int) -> Box:
        """Pad a face box to include hair (a strong gender cue)."""
        px, py = int(fb.w * 0.4), int(fb.h * 0.5)
        x0, y0 = max(0, fb.x - px), max(0, fb.y - py)
        x1, y1 = min(w, fb.x + fb.w + px), min(h, fb.y + fb.h + py)
        return Box(x0, y0, x1 - x0, y1 - y0, fb.score)

    def _label(self, score: GenderScore, source: str) -> tuple[str, bool]:
        margin = abs(score.female - score.male)
        # Body-only classification is inherently less reliable.
        low = (margin < self.margin_low) or (source == "body") or (source == "image")
        if score.female == 0 and score.male == 0:
            return "unknown", True
        return score.label, low

    def run(
        self, img_bgr: np.ndarray, conf: float = 0.3, face_conf: float = 0.25
    ) -> DetectResult:
        h, w = img_bgr.shape[:2]
        persons = self.person.detect(img_bgr, conf=conf)
        faces = self.face.detect(img_bgr, conf=face_conf)

        results: list[CharacterResult] = []

        if persons:
            used_faces = set()
            for pb in persons:
                # find the largest face whose center is inside this person box
                cand = [
                    (j, fb) for j, fb in enumerate(faces)
                    if j not in used_faces and box_contains_center(pb, fb)
                ]
                if cand:
                    j, fb = max(cand, key=lambda t: t[1].area)
                    used_faces.add(j)
                    ebox = self._expand_face(fb, w, h)
                    crop = img_bgr[ebox.y:ebox.y + ebox.h, ebox.x:ebox.x + ebox.w]
                    score = self.clf.classify(crop)
                    gender, low = self._label(score, "face")
                    results.append(CharacterResult(pb, gender, score, "face", low, fb))
                else:
                    crop = img_bgr[pb.y:pb.y + pb.h, pb.x:pb.x + pb.w]
                    score = self.clf.classify(crop)
                    gender, low = self._label(score, "body")
                    results.append(CharacterResult(pb, gender, score, "body", low, None))
            return DetectResult(results, (h, w))

        # No persons: use faces alone.
        if faces:
            for fb in faces:
                ebox = self._expand_face(fb, w, h)
                crop = img_bgr[ebox.y:ebox.y + ebox.h, ebox.x:ebox.x + ebox.w]
                score = self.clf.classify(crop)
                gender, low = self._label(score, "face")
                results.append(CharacterResult(ebox, gender, score, "face", low, fb))
            return DetectResult(results, (h, w))

        # Nothing detected: classify the whole image as one region.
        score = self.clf.classify(img_bgr)
        gender, low = self._label(score, "image")
        whole = Box(0, 0, w, h, 1.0)
        results.append(CharacterResult(whole, gender, score, "image", low, None))
        return DetectResult(results, (h, w))
