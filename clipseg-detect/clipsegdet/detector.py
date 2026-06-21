"""CLIPSeg open-vocabulary detector backed by OpenCV 5 ``cv2.dnn`` (CPU-only).

Given an image and a free-text prompt, runs the CLIPSeg ONNX model through
``cv2.dnn`` and returns a per-pixel probability heatmap. Helpers turn that into a
binary mask, bounding boxes, an overlay, and a human-readable explanation.

ONNX I/O (Xenova/clipseg-rd64-refined):
    inputs : pixel_values [1,3,352,352] f32, input_ids/attention_mask [1,77] i32
    output : logits [352,352]  (per-pixel; apply sigmoid for probability)

Preprocessing (preprocessor_config.json): resize to 352x352 (no crop), RGB,
scale to [0,1], normalize with ImageNet mean/std.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .cv_loader import cv2
from .tokenizer import ClipTokenizer

INPUT_SIZE = 352
IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


@dataclass
class Detection:
    """Result of detecting one prompt in one image."""

    prompt: str
    prob: np.ndarray              # (H, W) float32 in [0,1], resized to original image
    mask: np.ndarray              # (H, W) bool, prob > threshold
    threshold: float
    boxes: list[tuple[int, int, int, int]] = field(default_factory=list)  # x,y,w,h
    image_shape: tuple[int, int] = (0, 0)  # (H, W) of original image

    @property
    def max_prob(self) -> float:
        return float(self.prob.max()) if self.prob.size else 0.0

    @property
    def coverage(self) -> float:
        """Fraction of pixels above threshold."""
        return float(self.mask.mean()) if self.mask.size else 0.0

    @property
    def found(self) -> bool:
        return bool(self.mask.any())

    @property
    def centroid(self) -> tuple[float, float] | None:
        """(x, y) centroid of the mask in [0,1] image coordinates, or None."""
        ys, xs = np.where(self.mask)
        if len(xs) == 0:
            return None
        h, w = self.image_shape
        return (float(xs.mean()) / w, float(ys.mean()) / h)

    def explain(self) -> str:
        """One-line human-readable explanation."""
        if not self.found:
            return (
                f'"{self.prompt}": not found '
                f"(max confidence {self.max_prob:.2f} < threshold {self.threshold:.2f})"
            )
        c = self.centroid
        loc = f"centroid ({c[0]:.2f}, {c[1]:.2f})" if c else ""
        return (
            f'detected "{self.prompt}": confidence {self.max_prob:.2f}, '
            f"coverage {self.coverage * 100:.1f}%, {len(self.boxes)} region(s), {loc}"
        )


class ClipSegDetector:
    """Wraps the CLIPSeg ONNX model loaded through ``cv2.dnn``."""

    INPUT_IMAGE = "pixel_values"
    INPUT_IDS = "input_ids"
    INPUT_MASK = "attention_mask"

    def __init__(
        self,
        model_path: str | Path,
        vocab_path: str | Path,
        merges_path: str | Path,
    ):
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise FileNotFoundError(
                f"CLIPSeg ONNX model not found: {self.model_path}\n"
                "Run tools/download_model.py (see README)."
            )
        self.net = cv2.dnn.readNetFromONNX(str(self.model_path))
        try:
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        except cv2.error:
            pass
        self.tokenizer = ClipTokenizer(vocab_path, merges_path)

    # ------------------------------------------------------------- inference
    def _preprocess(self, img_bgr: np.ndarray) -> np.ndarray:
        resized = cv2.resize(img_bgr, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_CUBIC)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        rgb = (rgb - IMAGENET_MEAN) / IMAGENET_STD
        return np.transpose(rgb, (2, 0, 1))[None].astype(np.float32)

    def heatmap(self, img_bgr: np.ndarray, prompt: str) -> np.ndarray:
        """Return the raw 352x352 probability heatmap for ``prompt``."""
        ids, attn = self.tokenizer.tokenize(prompt)
        self.net.setInput(self._preprocess(img_bgr), self.INPUT_IMAGE)
        self.net.setInput(ids, self.INPUT_IDS)
        self.net.setInput(attn, self.INPUT_MASK)
        logits = np.asarray(self.net.forward(), dtype=np.float32).reshape(INPUT_SIZE, INPUT_SIZE)
        return 1.0 / (1.0 + np.exp(-logits))  # sigmoid

    # ------------------------------------------------------------- detection
    def detect(
        self,
        img_bgr: np.ndarray,
        prompt: str,
        threshold: float = 0.5,
        min_area_frac: float = 0.005,
    ) -> Detection:
        """Detect ``prompt`` in ``img_bgr``; returns a :class:`Detection`.

        The heatmap is upsampled to the original image size before thresholding,
        so masks and boxes are in original-image coordinates.
        """
        h, w = img_bgr.shape[:2]
        prob_small = self.heatmap(img_bgr, prompt)
        prob = cv2.resize(prob_small, (w, h), interpolation=cv2.INTER_CUBIC)
        prob = np.clip(prob, 0.0, 1.0)
        mask = prob > threshold

        boxes = _mask_to_boxes(mask, min_area=int(min_area_frac * h * w))
        return Detection(
            prompt=prompt, prob=prob, mask=mask, threshold=threshold,
            boxes=boxes, image_shape=(h, w),
        )

    def detect_multi(
        self,
        img_bgr: np.ndarray,
        prompts: list[str],
        threshold: float = 0.5,
    ) -> dict[str, np.ndarray]:
        """Return a ``{prompt: heatmap}`` dict (heatmaps upsampled to image size).

        Useful for competitive (argmax) labeling across prompts.
        """
        h, w = img_bgr.shape[:2]
        out: dict[str, np.ndarray] = {}
        for p in prompts:
            small = self.heatmap(img_bgr, p)
            out[p] = np.clip(cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC), 0, 1)
        return out

    def detect_objects(
        self,
        img_bgr: np.ndarray,
        prompts: list[str],
        threshold: float = 0.5,
        min_area_frac: float = 0.005,
    ) -> MultiDetection:
        """Multi-object detection with mutually-exclusive (argmax) masks.

        Each pixel is assigned to the single prompt with the highest probability,
        but only if that probability exceeds ``threshold`` (otherwise the pixel is
        left as background). Returns a :class:`MultiDetection`.
        """
        h, w = img_bgr.shape[:2]
        heats = self.detect_multi(img_bgr, prompts, threshold=threshold)
        stack = np.stack([heats[p] for p in prompts], axis=0)   # (P, H, W)
        winner = stack.argmax(axis=0)
        winner_conf = stack.max(axis=0)
        claimed = winner_conf > threshold

        objects: list[ObjectInstance] = []
        min_area = int(min_area_frac * h * w)
        for i, p in enumerate(prompts):
            owned = claimed & (winner == i)
            boxes = _mask_to_boxes(owned, min_area=min_area)
            objects.append(
                ObjectInstance(
                    prompt=p,
                    mask=owned,
                    boxes=boxes,
                    peak_prob=float(heats[p].max()),
                    coverage=float(owned.mean()),
                )
            )
        return MultiDetection(
            objects=objects,
            image_shape=(h, w),
            background_frac=float((~claimed).mean()),
        )


@dataclass
class ObjectInstance:
    """One detected object (a prompt, possibly with several regions)."""

    prompt: str
    mask: np.ndarray                          # (H, W) bool, mutually exclusive
    boxes: list[tuple[int, int, int, int]] = field(default_factory=list)
    peak_prob: float = 0.0                    # highest heatmap prob for this prompt
    coverage: float = 0.0                     # fraction of image pixels owned

    @property
    def found(self) -> bool:
        return bool(self.mask.any())


@dataclass
class MultiDetection:
    """Result of detecting several prompts with mutually-exclusive (argmax) masks."""

    objects: list[ObjectInstance]
    image_shape: tuple[int, int]              # (H, W)
    background_frac: float = 0.0              # pixels below threshold for every prompt

    def explain(self) -> list[str]:
        lines = []
        for o in self.objects:
            if o.found:
                lines.append(
                    f'  "{o.prompt}": {o.coverage * 100:5.1f}% of image, '
                    f"peak {o.peak_prob:.2f}, {len(o.boxes)} region(s)"
                )
            else:
                lines.append(f'  "{o.prompt}": not present (peak {o.peak_prob:.2f})')
        lines.append(f"  [background/unclaimed]: {self.background_frac * 100:.1f}%")
        return lines

    def to_dict(self) -> dict:
        h, w = self.image_shape
        return {
            "image_size": {"height": h, "width": w},
            "background_fraction": round(self.background_frac, 4),
            "objects": [
                {
                    "prompt": o.prompt,
                    "found": o.found,
                    "peak_confidence": round(o.peak_prob, 4),
                    "coverage": round(o.coverage, 4),
                    "boxes": [
                        {"x": x, "y": y, "w": bw, "h": bh}
                        for (x, y, bw, bh) in o.boxes
                    ],
                }
                for o in self.objects
            ],
        }


def _mask_to_boxes(mask: np.ndarray, min_area: int = 0) -> list[tuple[int, int, int, int]]:
    """Connected-component bounding boxes (x, y, w, h) for a boolean mask."""
    m = mask.astype(np.uint8)
    contours, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes: list[tuple[int, int, int, int]] = []
    for c in contours:
        x, y, bw, bh = cv2.boundingRect(c)
        if bw * bh >= min_area:
            boxes.append((x, y, bw, bh))
    boxes.sort(key=lambda b: b[2] * b[3], reverse=True)
    return boxes


# --------------------------------------------------------------------------- #
#  Visualization helpers                                                       #
# --------------------------------------------------------------------------- #
def make_overlay(
    img_bgr: np.ndarray,
    det: Detection,
    alpha: float = 0.5,
    draw_boxes: bool = True,
) -> np.ndarray:
    """Blend the heatmap over the image and optionally draw boxes."""
    heat = cv2.applyColorMap((det.prob * 255).astype(np.uint8), cv2.COLORMAP_JET)
    overlay = cv2.addWeighted(img_bgr, 1 - alpha, heat, alpha, 0)
    if draw_boxes:
        for (x, y, bw, bh) in det.boxes:
            cv2.rectangle(overlay, (x, y), (x + bw, y + bh), (0, 255, 0), 2)
    return overlay


def mask_to_png(det: Detection) -> np.ndarray:
    """Return a uint8 0/255 single-channel mask image."""
    return (det.mask.astype(np.uint8)) * 255


# Distinct BGR colors for multi-object labeling.
PALETTE = [
    (60, 76, 231), (113, 204, 46), (219, 152, 52), (182, 89, 155),
    (15, 196, 241), (94, 73, 52), (34, 126, 230), (199, 195, 189),
]


def make_multi_overlay(
    img_bgr: np.ndarray,
    multi: MultiDetection,
    alpha: float = 0.5,
    draw_labels: bool = True,
) -> np.ndarray:
    """Render mutually-exclusive object masks as colored regions + labeled boxes."""
    out = img_bgr.copy()
    tint = img_bgr.copy()
    for i, obj in enumerate(multi.objects):
        if not obj.found:
            continue
        color = PALETTE[i % len(PALETTE)]
        tint[obj.mask] = color
    cv2.addWeighted(tint, alpha, out, 1 - alpha, 0, dst=out)

    for i, obj in enumerate(multi.objects):
        if not obj.found:
            continue
        color = PALETTE[i % len(PALETTE)]
        for (x, y, bw, bh) in obj.boxes:
            cv2.rectangle(out, (x, y), (x + bw, y + bh), color, 2)
            if draw_labels:
                label = f"{obj.prompt} {obj.peak_prob:.2f}"
                (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                cv2.rectangle(out, (x, y - th - 6), (x + tw + 4, y), color, -1)
                cv2.putText(out, label, (x + 2, y - 4),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return out
