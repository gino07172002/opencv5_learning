#!/usr/bin/env python
"""Download models for box-prompted instance separation (CPU-only, no torch).

SAM (Segment Anything) is split into a heavy image **encoder** and a light
**decoder** that takes box/point prompts. We use the MobileSAM ONNX export
(small, CPU-friendly) and run both halves through onnxruntime.

    pip install -U huggingface_hub onnxruntime
    python tools/download_models.py            # MobileSAM encoder + decoder

The YOLOv8 anime person/face detectors and the ISNet anime-seg model are
*reused from the sibling projects* (anime-gender-detect / anime-seg-detect) and
are not re-downloaded here. If those folders are missing, run their downloaders:

    (cd ../anime-gender-detect && python tools/download_models.py)
    (cd ../anime-seg-detect    && python tools/download_model.py)
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

# SAM2-hiera-tiny ONNX (onnx-community). SAM2 separates overlapping bodies much
# more cleanly than MobileSAM (vit-tiny) — which is the whole point here — while
# staying CPU-runnable. The encoder takes a 1024² ImageNet-normalized image; the
# decoder takes box/point prompts plus the encoder's high-res feature maps.
JOBS = [
    ("onnx-community/sam2-hiera-tiny",
     "onnx/vision_encoder.onnx", "sam2_encoder.onnx"),
    ("onnx-community/sam2-hiera-tiny",
     "onnx/prompt_encoder_mask_decoder.onnx", "sam2_decoder.onnx"),
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", default="models")
    args = ap.parse_args()

    from huggingface_hub import hf_hub_download

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for repo, src, dst_name in JOBS:
        path = hf_hub_download(repo_id=repo, filename=src)
        dst = out / dst_name
        shutil.copyfile(path, dst)
        print(f"{dst}  ({dst.stat().st_size / 1e6:.1f} MB)")

    print("\nDone. Try:")
    print("  python separate_instances.py samples/h.jpg")
    print("\nThis reuses the detectors + anime-seg model from the sibling projects.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
