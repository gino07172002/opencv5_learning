#!/usr/bin/env python
"""Download the CLIPSeg ONNX model + tokenizer from Xenova/clipseg-rd64-refined.

CPU-only, no torch. Fetches the *full-precision* model by default — the quantized
variants use ONNX ops (DynamicQuantizeLinear) that OpenCV's cv2.dnn cannot load.

    pip install -U huggingface_hub
    python tools/download_model.py            # -> models/clipseg.onnx (545 MB) + tokenizer
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

REPO = "Xenova/clipseg-rd64-refined"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", default="models")
    args = ap.parse_args()

    from huggingface_hub import hf_hub_download

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    files = {
        "onnx/model.onnx": "clipseg.onnx",
        "vocab.json": "vocab.json",
        "merges.txt": "merges.txt",
        "preprocessor_config.json": "preprocessor_config.json",
        "config.json": "config.json",
    }
    for src, dst_name in files.items():
        path = hf_hub_download(repo_id=REPO, filename=src)
        dst = out_dir / dst_name
        shutil.copyfile(path, dst)
        print(f"{dst}  ({dst.stat().st_size / 1e6:.1f} MB)")

    print("\nDone. Try:")
    print('  python detect.py path/to/image.jpg "a dog"')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
