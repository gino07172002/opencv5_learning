"""Specific anime character / prop detection by example (CPU-only).

Register a character from one or more example images (optionally a box around it)
under a name, then find that same character in new images — across pose, outfit,
and art-style changes. Identity matching uses CCIP (deepghs/ccip), an anime
character-identity model, run on CPU via onnxruntime; instance localization in
new images reuses a YOLOv8 person detector via cv2.dnn.

Engine note: every sibling project runs inference through OpenCV's cv2.dnn. CCIP
is the one exception — its caformer LayerNorm isn't supported by cv2.dnn 5.0.0,
so the character embedder uses onnxruntime (still CPU-only, still no PyTorch).
"""

__version__ = "0.1.0"
