#!/usr/bin/env python
"""Download CLIP ONNX + tokenizer assets from Xenova/clip-vit-base-patch32.

Fetches the vision/text encoders and tokenizer files into ``models/`` with the
names the search tool expects. CPU-only — no torch needed.

    pip install -U huggingface_hub
    python tools/download_models.py              # full-precision models
    python tools/download_models.py --quantized  # smaller, faster on CPU
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

REPO = "Xenova/clip-vit-base-patch32"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", default="models")
    ap.add_argument("--quantized", action="store_true",
                    help="Use *_quantized.onnx (smaller, faster on CPU).")
    ap.add_argument("--uint8", action="store_true",
                    help="Use *_uint8.onnx (smallest).")
    args = ap.parse_args()

    from huggingface_hub import hf_hub_download

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.uint8:
        vis, txt = "vision_model_uint8.onnx", "text_model_uint8.onnx"
    elif args.quantized:
        vis, txt = "vision_model_quantized.onnx", "text_model_quantized.onnx"
    else:
        vis, txt = "vision_model.onnx", "text_model.onnx"

    onnx_files = {
        f"onnx/{vis}": "clip_image_encoder.onnx",
        f"onnx/{txt}": "clip_text_encoder.onnx",
    }
    tokenizer_files = [
        "vocab.json",
        "merges.txt",
        "preprocessor_config.json",
        "tokenizer_config.json",
    ]

    for src, dst_name in onnx_files.items():
        path = hf_hub_download(repo_id=REPO, filename=src)
        dst = out_dir / dst_name
        shutil.copyfile(path, dst)
        print(f"{dst}  ({dst.stat().st_size / 1e6:.1f} MB)")

    for fname in tokenizer_files:
        try:
            path = hf_hub_download(repo_id=REPO, filename=fname)
            shutil.copyfile(path, out_dir / fname)
            print(f"{out_dir / fname}")
        except Exception as exc:  # noqa: BLE001
            print(f"[skip] {fname}: {exc}")

    print("\nDone. Try:")
    print("  python app.py index ./images")
    print("  python app.py search-by-image query.jpg --topk 5")
    print('  python app.py search "a dog on grass" --topk 5')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
