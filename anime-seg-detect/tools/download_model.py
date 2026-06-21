#!/usr/bin/env python
"""Download the anime-segmentation ONNX model (CPU-only, no torch).

Default: skytnt/anime-seg `isnetis.onnx` (ISNet, 1024x1024 character matting),
which loads and runs in OpenCV's cv2.dnn.

    pip install -U huggingface_hub
    python tools/download_model.py
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

REPO = "skytnt/anime-seg"
FILENAME = "isnetis.onnx"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", default="models")
    args = ap.parse_args()

    from huggingface_hub import hf_hub_download

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = hf_hub_download(repo_id=REPO, filename=FILENAME)
    dst = out_dir / FILENAME
    shutil.copyfile(path, dst)
    print(f"{dst}  ({dst.stat().st_size / 1e6:.1f} MB)")
    print("\nDone. Try:")
    print("  python segment.py image.jpg --alpha")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
