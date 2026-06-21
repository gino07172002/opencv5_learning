"""[OpenCV5-DNN] Patch-feature anomaly detection (DINOv2 via cv2.dnn).

Exercises the rewritten OpenCV 5 DNN engine: a DINOv2 backbone is loaded and run
through ``cv2.dnn.readNetFromONNX`` (CPU). This is a PatchCore-style detector:

  build  : run good parts through DINOv2 -> a memory bank of "normal" patch
           features (subsampled).
  score  : run a test part -> for each patch, distance to the nearest normal
           patch -> a coarse anomaly grid -> upsampled anomaly heatmap.

It needs no defect labels (learns only from good parts) and complements the
[CLASSIC] half on low-contrast / print defects that differencing misses.

Everything here is tagged [OpenCV5-DNN] in logs to distinguish it from the
traditional [CLASSIC] imgproc half.
"""

from __future__ import annotations

import numpy as np

from .cv_loader import cv2, require_opencv5

TAG = "[OpenCV5-DNN]"

# DINOv2 small: 224 input, patch 14 -> 16x16 grid, 384-d features.
INPUT_SIZE = 224
GRID = 16
IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


class DinoAnomaly:
    """DINOv2 patch-feature extractor + normal memory bank (cv2.dnn, CPU)."""

    def __init__(self, model_path: str):
        # Guard: this half is labeled [OpenCV5-DNN]; refuse to run it on OpenCV 4.
        require_opencv5(5)
        # The OpenCV 5 DNN engine loads & runs the DINOv2 ONNX on CPU.
        self.net = cv2.dnn.readNetFromONNX(str(model_path))
        try:
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        except cv2.error:
            pass
        self.memory: np.ndarray | None = None  # (M, 384) L2-normalized

    # ------------------------------------------------------------- features
    def patch_features(self, img_bgr: np.ndarray) -> np.ndarray:
        """Return the (GRID*GRID, 384) patch features for one image."""
        r = cv2.resize(img_bgr, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(r, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        rgb = (rgb - IMAGENET_MEAN) / IMAGENET_STD
        self.net.setInput(np.transpose(rgb, (2, 0, 1))[None].astype(np.float32))
        out = np.asarray(self.net.forward())[0]   # (1+GRID*GRID, 384)
        return out[1:].astype(np.float32)         # drop CLS

    @staticmethod
    def _l2(x: np.ndarray) -> np.ndarray:
        return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-8)

    # ------------------------------------------------------------- memory
    def build_memory(self, good_imgs, subsample: int = 4096, verbose: bool = False):
        """Build the normal-patch memory bank from good-part images."""
        feats = []
        for i, img in enumerate(good_imgs):
            feats.append(self.patch_features(img))
            if verbose and (i + 1) % 10 == 0:
                print(f"{TAG} extracted patches from {i + 1} good parts "
                      f"[DINOv2 @ cv2.dnn]")
        allp = np.vstack(feats)
        if subsample and allp.shape[0] > subsample:
            idx = np.random.default_rng(0).choice(allp.shape[0], subsample, replace=False)
            allp = allp[idx]
        self.memory = self._l2(allp)
        if verbose:
            print(f"{TAG} memory bank: {self.memory.shape[0]} normal patches "
                  f"x {self.memory.shape[1]}-d [DINOv2 @ cv2.dnn]")
        return self.memory

    def set_memory(self, memory: np.ndarray):
        self.memory = self._l2(np.asarray(memory, dtype=np.float32))

    # ------------------------------------------------------------- scoring
    def anomaly_grid(self, img_bgr: np.ndarray) -> np.ndarray:
        """Per-patch anomaly score grid (GRID, GRID): 1 - max cosine to memory."""
        if self.memory is None:
            raise RuntimeError("Memory bank not built/loaded.")
        pf = self._l2(self.patch_features(img_bgr))     # (256, 384)
        sim = pf @ self.memory.T                          # (256, M)
        score = 1.0 - sim.max(axis=1)                     # (256,)
        return score.reshape(GRID, GRID)

    def anomaly_map(self, img_bgr: np.ndarray, out_hw: tuple[int, int]) -> np.ndarray:
        """Upsampled anomaly heatmap at ``out_hw`` (H, W), float32."""
        grid = self.anomaly_grid(img_bgr)
        h, w = out_hw
        return cv2.resize(grid.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
