"""Anime character segmentation via ISNet on OpenCV 5 (CPU-only).

Cuts anime/illustration characters cleanly from the background, producing a
pixel-accurate (1024x1024) mask, a cutout, and a transparent RGBA PNG. A single
ISNet ONNX model runs entirely through ``cv2.dnn`` — no PyTorch.

This is the foreground (character vs background) stage. It does not separate
individuals or genders; that is a later stage built on top of this mask.
"""

__version__ = "0.1.0"
