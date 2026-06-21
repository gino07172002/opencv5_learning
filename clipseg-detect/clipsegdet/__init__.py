"""Open-vocabulary, mask-based, explainable detection via CLIPSeg on OpenCV 5.

CPU-only. A single CLIPSeg ONNX model is run through ``cv2.dnn`` (no PyTorch):
given an image + a free-text prompt, it produces a per-pixel heatmap, which is
thresholded into a mask and summarized into a human-readable explanation.
"""

__version__ = "0.1.0"
