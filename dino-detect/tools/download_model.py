#!/usr/bin/env python
"""Download the DINOv2 ONNX model from onnx-community (CPU-only, no torch).

Fetches the *full-precision* model by default; quantized variants may use ONNX
ops cv2.dnn can't load.

    pip install -U huggingface_hub
    python tools/download_model.py             # dinov2-small  (~88 MB)
    python tools/download_model.py --size base  # dinov2-base  (larger, better)
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

REPOS = {
    "small": "onnx-community/dinov2-small",
    "base": "onnx-community/dinov2-base",
    "large": "onnx-community/dinov2-large",
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--size", choices=list(REPOS), default="small")
    ap.add_argument("--out-dir", default="models")
    args = ap.parse_args()

    from huggingface_hub import hf_hub_download

    repo = REPOS[args.size]
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    files = {
        "onnx/model.onnx": f"dinov2_{args.size}.onnx",
        "preprocessor_config.json": "preprocessor_config.json",
        "config.json": "config.json",
    }
    for src, dst_name in files.items():
        path = hf_hub_download(repo_id=repo, filename=src)
        dst = out_dir / dst_name
        shutil.copyfile(path, dst)
        print(f"{dst}  ({dst.stat().st_size / 1e6:.1f} MB)")

    print("\nDone. Try:")
    print('  python match.py --example example.jpg --target scene.jpg')
    if args.size != "small":
        print(f"  (set DINODET_MODEL=models/dinov2_{args.size}.onnx or pass --model)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
