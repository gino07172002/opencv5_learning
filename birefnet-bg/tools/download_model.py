#!/usr/bin/env python
"""Download a BiRefNet ONNX model for background removal (CPU, no torch).

Variants:
    lite     onnx-community/BiRefNet_lite-ONNX   (default; general, ~224 MB)
    full     onnx-community/BiRefNet-ONNX        (general, larger/slower)
    toonout  sprited/birefnet-toonout-onnx       (anime / cartoon specialized)

    pip install -U huggingface_hub onnxruntime
    python tools/download_model.py                 # lite
    python tools/download_model.py --variant toonout
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

VARIANTS = {
    "lite": ("onnx-community/BiRefNet_lite-ONNX", "onnx/model.onnx", "birefnet_lite.onnx"),
    "full": ("onnx-community/BiRefNet-ONNX", "onnx/model.onnx", "birefnet_full.onnx"),
    "toonout": ("sprited/birefnet-toonout-onnx", "birefnet-toonout.onnx",
                "birefnet_toonout.onnx"),
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", choices=list(VARIANTS), default="lite")
    ap.add_argument("--out-dir", default="models")
    args = ap.parse_args()

    from huggingface_hub import hf_hub_download

    repo, src, dst_name = VARIANTS[args.variant]
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = hf_hub_download(repo_id=repo, filename=src)
    dst = out / dst_name
    shutil.copyfile(path, dst)
    print(f"{dst}  ({dst.stat().st_size / 1e6:.1f} MB)  [{args.variant}]")
    if args.variant != "lite":
        print(f"Note: default model is birefnet_lite.onnx; pass --model {dst} to use this one.")
    print("\nDone. Try:")
    print(f"  python removebg.py image.jpg --alpha"
          + (f" --model {dst}" if args.variant != "lite" else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
