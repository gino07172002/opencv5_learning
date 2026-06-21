#!/usr/bin/env python
"""Download the three ONNX models for anime gender detection (CPU-only, no torch).

    person_detect.onnx  deepghs/anime_person_detection  (YOLOv8)
    face_detect.onnx    deepghs/anime_face_detection     (YOLOv8)
    wd_tagger.onnx + wd_tags.csv   SmilingWolf/wd-vit-tagger-v3

    pip install -U huggingface_hub
    python tools/download_models.py
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", default="models")
    args = ap.parse_args()

    from huggingface_hub import hf_hub_download

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    jobs = [
        ("deepghs/anime_person_detection", "person_detect_v1.3_s/model.onnx", "person_detect.onnx"),
        ("deepghs/anime_face_detection", "face_detect_v1.4_n/model.onnx", "face_detect.onnx"),
        ("SmilingWolf/wd-vit-tagger-v3", "model.onnx", "wd_tagger.onnx"),
        ("SmilingWolf/wd-vit-tagger-v3", "selected_tags.csv", "wd_tags.csv"),
    ]
    for repo, src, dst_name in jobs:
        path = hf_hub_download(repo_id=repo, filename=src)
        dst = out / dst_name
        shutil.copyfile(path, dst)
        print(f"{dst}  ({dst.stat().st_size / 1e6:.1f} MB)")

    print("\nDone. Try:")
    print("  python detect_gender.py image.jpg")
    print("\nFor --masks, also get the anime-seg model in ../anime-seg-detect:")
    print("  (cd ../anime-seg-detect && python tools/download_model.py)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
