"""Example-based (one-shot) visual detection via DINOv2 on OpenCV 5 (CPU-only).

Give an *example* image (optionally a box around the thing of interest) and a
*target* image; this matches DINOv2 patch features by cosine similarity to find
where the target contains regions that look like the example — a heatmap, a mask,
bounding boxes, and a one-line explanation. No text, no PyTorch; inference runs
entirely through ``cv2.dnn``.
"""

__version__ = "0.1.0"
