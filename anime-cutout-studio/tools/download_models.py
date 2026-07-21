#!/usr/bin/env python
"""Download every model Anime Cutout Studio needs, into ``models/`` (CPU-only).

    pip install -U huggingface_hub          # (already in requirements.txt)
    python tools/download_models.py         # ~1.7 GB, one time

All models come from public Hugging Face repos and run through onnxruntime /
cv2.dnn — no PyTorch. Files already present are skipped, so re-running only
fetches what is missing (use --force to re-download everything).

Provenance (repo_id, path within repo, local filename):
  onnx-community/sam2-hiera-tiny  — SAM2 instance separation
  deepghs/anime_person_detection / anime_face_detection — YOLOv8 box prompts
  SmilingWolf/wd-vit-tagger-v3    — male/female tagger
  skytnt/anime-seg                — ISNet foreground matte (optional refinement)
  Xenova/clipseg-rd64-refined     — CLIPSeg text->region (full precision only;
                                    quantized variants use ops cv2.dnn can't load)
  Carve/LaMa-ONNX                 — LaMa inpainting of occluded regions
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

# (repo_id, filename within the HF repo, local filename under models/)
JOBS = [
    ("onnx-community/sam2-hiera-tiny", "onnx/vision_encoder.onnx", "sam2_encoder.onnx"),
    ("onnx-community/sam2-hiera-tiny", "onnx/prompt_encoder_mask_decoder.onnx", "sam2_decoder.onnx"),
    ("deepghs/anime_person_detection", "person_detect_v1.3_s/model.onnx", "person_detect.onnx"),
    ("deepghs/anime_face_detection", "face_detect_v1.4_n/model.onnx", "face_detect.onnx"),
    ("SmilingWolf/wd-vit-tagger-v3", "model.onnx", "wd_tagger.onnx"),
    ("SmilingWolf/wd-vit-tagger-v3", "selected_tags.csv", "wd_tags.csv"),
    ("skytnt/anime-seg", "isnetis.onnx", "isnetis.onnx"),
    ("Xenova/clipseg-rd64-refined", "onnx/model.onnx", "clipseg.onnx"),
    ("Xenova/clipseg-rd64-refined", "vocab.json", "vocab.json"),
    ("Xenova/clipseg-rd64-refined", "merges.txt", "merges.txt"),
    ("Carve/LaMa-ONNX", "lama_fp32.onnx", "lama_fp32.onnx"),
]

_DEFAULT_OUT = Path(__file__).resolve().parents[1] / "models"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default=str(_DEFAULT_OUT),
                    help="where to place the model files (default: <repo>/models)")
    ap.add_argument("--force", action="store_true",
                    help="re-download even if the file already exists")
    args = ap.parse_args()

    try:
        from huggingface_hub import hf_hub_download
    except ImportError:
        print("huggingface_hub is required. Install with:\n"
              "  pip install -r requirements.txt")
        return 1

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    for repo, src, dst_name in JOBS:
        dst = out / dst_name
        if dst.is_file() and not args.force:
            print(f"{dst}  (exists, skipped)")
            continue
        cached = hf_hub_download(repo_id=repo, filename=src)
        shutil.copyfile(cached, dst)
        print(f"{dst}  ({dst.stat().st_size / 1e6:.1f} MB)")

    print(f"\nDone. Models are in {out}. Run the studio with:  python run.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
