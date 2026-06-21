#!/usr/bin/env python
"""Download the CCIP anime-character-identity ONNX (CPU-only, no torch).

CCIP runs via onnxruntime (its caformer LayerNorm isn't supported by cv2.dnn).
The person detector for query-time cropping is shared with anime-gender-detect.

    pip install -U huggingface_hub onnxruntime
    python tools/download_model.py
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

REPO = "deepghs/ccip_onnx"
VARIANT = "ccip-caformer-24-randaug-pruned"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", default="models")
    ap.add_argument("--variant", default=VARIANT)
    args = ap.parse_args()

    from huggingface_hub import hf_hub_download

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jobs = [
        (f"{args.variant}/model_feat.onnx", "ccip_feat.onnx"),
        (f"{args.variant}/metrics.json", "ccip_metrics.json"),
    ]
    for src, dst_name in jobs:
        path = hf_hub_download(repo_id=REPO, filename=src)
        dst = out / dst_name
        shutil.copyfile(path, dst)
        print(f"{dst}  ({dst.stat().st_size / 1e6:.1f} MB)")

    print("\nThe person detector is shared with anime-gender-detect; get it via:")
    print("  (cd ../anime-gender-detect && python tools/download_models.py)")
    print("\nThen try:")
    print("  python register.py add Alice ref.jpg")
    print("  python find.py scene.jpg --character Alice")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
