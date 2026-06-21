"""Anime character gender detection (CPU-only, OpenCV 5 cv2.dnn, no PyTorch).

Pipeline: detect character instances (YOLOv8 anime person detector), then label
each as male/female with a WD tagger. Faces give the most reliable gender cue, so
a face is used when one is found inside the person box; otherwise the full body is
used and the result is flagged low-confidence (important for H-game / cropped art
where faces are often absent).

Three ONNX models, all run through cv2.dnn on CPU:
    person_detect.onnx  (deepghs/anime_person_detection, YOLOv8)
    face_detect.onnx    (deepghs/anime_face_detection, YOLOv8)
    wd_tagger.onnx      (SmilingWolf/wd-vit-tagger-v3)
"""

__version__ = "0.1.0"
