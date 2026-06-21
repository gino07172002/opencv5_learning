"""High-quality background removal with BiRefNet (CPU, onnxruntime).

A SOTA dichotomous-segmentation model (BiRefNet) for clean cutouts / alpha
mattes. Produces sharper edges than the ISNet used in the sibling
anime-seg-detect, at the cost of speed.

ENGINE NOTE — this is the deliberate exception in the toolkit:
    BiRefNet's Swin-transformer backbone does NOT run correctly under OpenCV's
    cv2.dnn (OpenCV 5.0's engine loads & forwards it but silently produces
    garbage values ~1e27 -> empty mask). So inference runs on **onnxruntime**
    (CPU, still no PyTorch). cv2 is used only for image I/O.
    For the cv2.dnn, fast path, use anime-seg-detect (ISNet) instead.

Positioning: offline, high-quality single-subject background removal — not a
real-time tool (CPU inference is ~30 s/image at 1024).
"""

__version__ = "0.1.0"
