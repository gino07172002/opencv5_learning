"""Hybrid AOI surface-defect inspection (CPU-only).

Combines two halves, clearly separated throughout the code, logs, and outputs:

  [CLASSIC]     traditional image processing (OpenCV imgproc): align the part to
                a golden reference, difference it, clean up morphologically, and
                flag suspect regions. No training, fully explainable.

  [OpenCV5-DNN] the rewritten OpenCV 5 DNN engine: a DINOv2 backbone (run through
                cv2.dnn) builds a memory bank of normal-part patch features, then
                scores each test patch's distance to normal -> an anomaly heatmap.

  fusion        combine the two into a final defect map, evaluated against the
                MVTec ground-truth masks (IoU / hit rate).

Log/file convention: lines and artifacts are tagged [CLASSIC] or [OpenCV5-DNN]
so it is always obvious which part is traditional and which exercises OpenCV 5.
"""

__version__ = "0.1.0"
