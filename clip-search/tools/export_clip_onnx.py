#!/usr/bin/env python
"""Export real CLIP image/text encoders to ONNX (run in a PyTorch environment).

This helper is intentionally kept *out* of the runtime path: the search tool
itself is CPU-only and uses OpenCV's cv2.dnn for inference (no PyTorch). You run
this once, on any machine that has torch + open_clip, to produce the ONNX assets
that the search tool then consumes.

Usage (in a torch env):
    pip install open_clip_torch torch onnx
    python tools/export_clip_onnx.py --model ViT-B-32 --pretrained openai --out-dir models

Outputs (into --out-dir):
    clip_image_encoder.onnx   input  'image' [1,3,224,224]  -> 'embedding' [1,D]
    clip_text_encoder.onnx    input  'text'  [1,77] int32    -> 'embedding' [1,D]

It also copies the BPE vocab (bpe_simple_vocab_16e6.txt.gz) next to the models
so text search works out of the box.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", default="ViT-B-32")
    ap.add_argument("--pretrained", default="openai")
    ap.add_argument("--out-dir", default="models")
    ap.add_argument("--opset", type=int, default=14)
    args = ap.parse_args()

    import torch
    import open_clip

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    model, _, _ = open_clip.create_model_and_transforms(
        args.model, pretrained=args.pretrained
    )
    model.eval()

    # ---- image encoder ----
    class ImageWrap(torch.nn.Module):
        def __init__(self, m):
            super().__init__()
            self.m = m

        def forward(self, image):
            return self.m.encode_image(image)

    img_path = out_dir / "clip_image_encoder.onnx"
    dummy_img = torch.randn(1, 3, 224, 224)
    torch.onnx.export(
        ImageWrap(model), dummy_img, str(img_path),
        input_names=["image"], output_names=["embedding"],
        opset_version=args.opset,
        dynamic_axes={"image": {0: "batch"}, "embedding": {0: "batch"}},
    )
    print(f"Wrote {img_path}")

    # ---- text encoder ----
    class TextWrap(torch.nn.Module):
        def __init__(self, m):
            super().__init__()
            self.m = m

        def forward(self, text):
            return self.m.encode_text(text)

    txt_path = out_dir / "clip_text_encoder.onnx"
    dummy_txt = torch.zeros(1, 77, dtype=torch.int32)
    torch.onnx.export(
        TextWrap(model), dummy_txt, str(txt_path),
        input_names=["text"], output_names=["embedding"],
        opset_version=args.opset,
        dynamic_axes={"text": {0: "batch"}, "embedding": {0: "batch"}},
    )
    print(f"Wrote {txt_path}")

    # ---- BPE vocab ----
    try:
        import open_clip.tokenizer as tok
        vocab_src = Path(tok.default_bpe())
        vocab_dst = out_dir / "bpe_simple_vocab_16e6.txt.gz"
        shutil.copyfile(vocab_src, vocab_dst)
        print(f"Copied BPE vocab -> {vocab_dst}")
    except Exception as exc:  # noqa: BLE001
        print(f"Could not copy BPE vocab automatically: {exc}")
        print("Manually place bpe_simple_vocab_16e6.txt.gz into the models dir.")

    print("\nDone. The CPU-only search tool can now use these ONNX files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
