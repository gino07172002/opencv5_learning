"""Box-prompted SAM2 (Hiera-tiny) via onnxruntime — CPU-only, no PyTorch.

SAM2 segments noticeably cleaner than MobileSAM on tangled/overlapping bodies,
which is exactly what instance separation needs. It is split into two ONNX
graphs (onnx-community/sam2-hiera-tiny):

* **encoder** ``pixel_values [1,3,1024,1024]`` (ImageNet-normalized RGB) ->
  ``image_embeddings [1,256,64,64]`` plus two high-res feature maps the decoder
  needs (``high_res_feats_0/1``). We resize the image to 1024² ourselves.
* **decoder** takes the embeddings + a prompt and returns three candidate masks
  at 256² with IoU scores; we upsample the best to the original size.

Prompt convention (point labels): ``2`` = box top-left, ``3`` = box bottom-
right, ``1`` = positive point (this character), ``0`` = negative point (a
*different* character — used to push the seam onto the real boundary between two
overlapping bodies). One encode per image; one cheap decode per character.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime as ort

from .cv_loader import cv2

ENCODER_SIZE = 1024
_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)


@dataclass
class SamMask:
    prob: np.ndarray   # (H, W) float32 — sigmoid(mask logits), original size
    iou: float         # SAM2's own quality estimate for this mask

    def binary(self, thr: float = 0.5) -> np.ndarray:
        return self.prob > thr


class SamSegmenter:
    """SAM2 encoder + prompt/mask decoder, box-prompted with optional points."""

    def __init__(self, encoder_path: str | Path, decoder_path: str | Path):
        for p in (encoder_path, decoder_path):
            if not Path(p).is_file():
                raise FileNotFoundError(
                    f"SAM2 ONNX not found: {p}\nRun tools/download_models.py."
                )
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 0  # let ORT pick
        self.enc = ort.InferenceSession(str(encoder_path),
                                        providers=["CPUExecutionProvider"])
        self.dec = ort.InferenceSession(str(decoder_path),
                                        providers=["CPUExecutionProvider"])
        self._enc_in = self.enc.get_inputs()[0].name
        self._enc_outs = [o.name for o in self.enc.get_outputs()]

    def encode(self, img_bgr: np.ndarray) -> "SamImage":
        """Run the heavy encoder once; returns a handle for cheap prompts."""
        h, w = img_bgr.shape[:2]
        resized = cv2.resize(img_bgr, (ENCODER_SIZE, ENCODER_SIZE))
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.transpose((rgb - _MEAN) / _STD, (2, 0, 1))[None].astype(np.float32)
        outs = self.enc.run(None, {self._enc_in: blob})
        emb = dict(zip(self._enc_outs, outs))
        return SamImage(self, emb, (h, w))


class SamImage:
    """An encoded image; prompt it repeatedly (the decoder is light)."""

    def __init__(self, seg: SamSegmenter, emb: dict, hw: tuple[int, int]):
        self.seg = seg
        self.emb = emb
        self.h, self.w = hw
        self.sx = ENCODER_SIZE / self.w
        self.sy = ENCODER_SIZE / self.h

    def _decode(self, pts, labs, mask_in=None) -> tuple[np.ndarray, np.ndarray]:
        """Run the decoder; return (3 prob masks at HxW, iou scores)."""
        feed = {
            "image_embeddings": self.emb["image_embeddings"],
            "high_res_feats_0": self.emb["high_res_feats_0"],
            "high_res_feats_1": self.emb["high_res_feats_1"],
            "input_points": np.array([pts], np.float32),
            "input_labels": np.array([labs], np.float32),
            "input_masks": (mask_in if mask_in is not None
                            else np.zeros((1, 1, 256, 256), np.float32)),
            "has_input_masks": np.array(
                [1.0 if mask_in is not None else 0.0], np.float32),
        }
        out = self.seg.dec.run(None, feed)
        masks = np.asarray(out[0], np.float32)          # (1,3,256,256)
        ious = np.asarray(out[1], np.float32).reshape(-1)
        low = masks.reshape(-1, masks.shape[-2], masks.shape[-1])  # (3,256,256)
        probs = np.stack([1.0 / (1.0 + np.exp(-cv2.resize(m, (self.w, self.h))))
                          for m in low])
        return probs, ious

    def prompt(
        self,
        box: tuple[int, int, int, int],
        pos_points: list[tuple[int, int]] | None = None,
        neg_points: list[tuple[int, int]] | None = None,
        refine: bool = True,
    ) -> SamMask:
        """Segment the character in ``box`` (x0,y0,x1,y1, original pixels).

        ``pos_points`` (e.g. this character's face) anchor the mask on the right
        body; ``neg_points`` (other characters' faces) push the boundary off
        neighbours. With ``refine`` the best mask is fed back once for a cleaner
        edge (SAM2's built-in mask-refinement input).
        """
        x0, y0, x1, y1 = box
        pts = [[x0 * self.sx, y0 * self.sy], [x1 * self.sx, y1 * self.sy]]
        labs = [2, 3]
        for px, py in (pos_points or []):
            pts.append([px * self.sx, py * self.sy]); labs.append(1)
        for px, py in (neg_points or []):
            pts.append([px * self.sx, py * self.sy]); labs.append(0)

        probs, ious = self._decode(pts, labs)
        j = int(np.argmax(ious))
        if refine:
            # Feed the chosen low-res logits back for one refinement pass.
            best_low = cv2.resize(np.log(probs[j] / (1 - probs[j] + 1e-6)),
                                  (256, 256))[None, None].astype(np.float32)
            probs, ious = self._decode(pts, labs, mask_in=best_low)
            j = int(np.argmax(ious))

        # Clip to the prompt box so a mask can't claim a neighbour's region.
        bm = np.zeros((self.h, self.w), dtype=bool)
        bm[y0:y1, x0:x1] = True
        return SamMask(prob=(probs[j] * bm).astype(np.float32), iou=float(ious[j]))
