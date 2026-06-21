"""Instance-separation pipeline: detect boxes -> SAM per box -> resolve overlaps.

Why this separates overlapping characters (the dark/light-skin case)
-------------------------------------------------------------------
A single foreground matte (ISNet) merges everyone into one blob, and the gender
project's "person-box ∩ foreground" masks bleed into each other wherever two
person boxes overlap. SAM instead segments *one object per prompt* by following
real image edges. Prompted with each character's box, it returns a mask that
stops at that character's silhouette — including the skin-tone seam where a
dark-skinned and a light-skinned body touch.

Steps
1. Detect characters (person detector; faces refine the prompt box toward the
   actual body when a person box is loose).
2. Encode the image once, then box-prompt SAM per character -> instance prob map.
3. Refine: multiply each instance by the anime foreground (drops background).
4. Resolve overlaps by per-pixel argmax of the (refined) instance probability,
   so every foreground pixel belongs to exactly one character.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .animeseg import AnimeForeground
from .detectors import Box, YoloDetector, box_contains_center
from .sam import SamSegmenter


@dataclass
class Instance:
    box: Box                 # prompt box (person, or face-tightened)
    prob: np.ndarray         # (H, W) float32 refined instance probability
    sam_iou: float           # SAM's quality estimate
    source: str              # "person" | "face"

    def binary(self, thr: float = 0.5) -> np.ndarray:
        return self.prob > thr


@dataclass
class InstanceResult:
    instances: list[Instance]
    labels: np.ndarray        # (H, W) int32; 0 = background, k = instance k (1-based)
    image_shape: tuple[int, int]

    def explain(self) -> str:
        if not self.instances:
            return "no characters detected"
        h, w = self.image_shape
        parts = []
        for i, inst in enumerate(self.instances, 1):
            cov = float(inst.binary().mean()) * 100
            parts.append(f"#{i} [{inst.source}] iou={inst.sam_iou:.2f} cov={cov:.1f}%")
        return f"{len(self.instances)} instance(s): " + "; ".join(parts)


class InstanceSeparator:
    def __init__(
        self,
        person: YoloDetector,
        sam: SamSegmenter,
        face: YoloDetector | None = None,
        foreground: AnimeForeground | None = None,
    ):
        self.person = person
        self.face = face
        self.sam = sam
        self.fg = foreground

    def _prompt_boxes(self, img_bgr, conf, face_conf, persons=None, faces=None):
        """Per-character prompt box + the faces inside it.

        Returns ``(box, source, own_faces)``. Faces are reliable positive anchors
        (they sit on exactly one person); a *different* character's face is a
        precise negative point that drives the seam onto the real boundary.

        ``persons``/``faces`` may be passed in (e.g. by a caller that already ran
        the same detectors, like the gender project) to skip re-detecting.
        """
        if faces is None:
            faces = self.face.detect(img_bgr, conf=face_conf) if self.face else []
        if persons is None:
            persons = self.person.detect(img_bgr, conf=conf)
        if persons:
            out = []
            for pb in persons:
                own = [f for f in faces if box_contains_center(pb, f)]
                out.append((pb, "person", own))
            return out, faces
        # No persons: each face is its own (small) instance.
        return [(f, "face", [f]) for f in faces], faces

    def run(
        self,
        img_bgr: np.ndarray,
        conf: float = 0.3,
        face_conf: float = 0.25,
        fg_min: float = 0.3,
        persons: list[Box] | None = None,
        faces: list[Box] | None = None,
    ) -> InstanceResult:
        h, w = img_bgr.shape[:2]
        prompts, all_faces = self._prompt_boxes(
            img_bgr, conf, face_conf, persons=persons, faces=faces)
        if not prompts:
            return InstanceResult([], np.zeros((h, w), np.int32), (h, w))

        fg = self.fg.probability(img_bgr) if self.fg is not None else None
        encoded = self.sam.encode(img_bgr)

        instances: list[Instance] = []
        for box, source, own_faces in prompts:
            pos = [f.center() for f in own_faces]
            own_set = {id(f) for f in own_faces}
            neg = [f.center() for f in all_faces if id(f) not in own_set]
            m = encoded.prompt(box.xyxy, pos_points=pos, neg_points=neg)
            prob = m.prob
            if fg is not None:
                # Keep SAM's shape but suppress anything the matte calls background.
                prob = prob * np.where(fg >= fg_min, 1.0, fg / fg_min)
            instances.append(Instance(box, prob.astype(np.float32), m.iou, source))

        labels = self._resolve_overlaps(instances, fg, fg_min)
        return InstanceResult(instances, labels, (h, w))

    @staticmethod
    def _resolve_overlaps(
        instances: list[Instance], fg: np.ndarray | None, fg_min: float
    ) -> np.ndarray:
        """Assign each foreground pixel to the single best instance (argmax prob)."""
        h, w = instances[0].prob.shape
        stack = np.stack([inst.prob for inst in instances], axis=0)  # (K, H, W)
        best = stack.argmax(axis=0)
        conf = stack.max(axis=0)
        # A pixel is foreground if some instance claims it confidently and the
        # matte (if present) agrees it's a character.
        active = conf > 0.5
        if fg is not None:
            active &= fg >= fg_min
        labels = np.where(active, best + 1, 0).astype(np.int32)
        return labels
