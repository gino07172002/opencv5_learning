#!/usr/bin/env python
"""CPU-only OpenCV 5 CLIP image-search CLI.

Commands
--------
    index            Build/refresh the image embedding index (.npz cache).
    search-by-image  Find images most similar to a query image.
    search           Find images most similar to a text query (if text model present).

Examples
--------
    python app.py index ./images
    python app.py search-by-image query.jpg --topk 5
    python app.py search "a dog on grass" --topk 5
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from clipsearch import config
from clipsearch.image_encoder import ClipImageEncoder
from clipsearch.index import ImageIndex
from clipsearch.text_encoder import load_text_encoder


def _print_results(results) -> None:
    if not results:
        print("No results.")
        return
    width = len(str(len(results)))
    for rank, r in enumerate(results, start=1):
        print(f"{rank:>{width}}. {r.score:.4f}  {r.path}")


# --------------------------------------------------------------------------- #
#  Commands                                                                    #
# --------------------------------------------------------------------------- #
def cmd_index(args: argparse.Namespace) -> int:
    encoder = ClipImageEncoder(args.image_model)
    existing = None
    if not args.rebuild and Path(args.index).is_file():
        try:
            existing = ImageIndex.load(args.index)
            print(f"Loaded existing cache with {len(existing)} embeddings (reusing).")
        except Exception as exc:  # noqa: BLE001
            print(f"Could not reuse cache ({exc}); rebuilding from scratch.")

    print(f"Indexing images under: {args.folder}")
    index = ImageIndex.build(args.folder, encoder, existing=existing)
    if index.is_empty:
        print("No images found / encoded. Nothing saved.")
        return 1
    index.save(args.index)
    print(f"Indexed {len(index)} images (dim={index.embeddings.shape[1]}).")
    print(f"Saved index cache -> {args.index}")
    return 0


def cmd_search_by_image(args: argparse.Namespace) -> int:
    index = ImageIndex.load(args.index)
    encoder = ClipImageEncoder(args.image_model)
    query_vec = encoder.encode_path(args.query)
    results = index.search(query_vec, topk=args.topk)
    print(f"Top {args.topk} matches for image: {args.query}\n")
    _print_results(results)
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    index = ImageIndex.load(args.index)
    text_encoder = load_text_encoder(
        args.text_model,
        vocab_path=args.vocab,
        merges_path=args.merges,
        gzip_path=args.bpe_vocab,
    )
    if text_encoder is None:
        print(
            "Text search is not available: a CLIP text-encoder ONNX model and the "
            "tokenizer assets are required.\n"
            f"  expected text model: {args.text_model}\n"
            f"  expected vocab.json: {args.vocab}\n"
            f"  expected merges.txt: {args.merges}\n"
            "See README ('Enabling text search'). Image search works without these.",
            file=sys.stderr,
        )
        return 2
    query_vec = text_encoder.encode_text(args.query)
    results = index.search(query_vec, topk=args.topk)
    print(f'Top {args.topk} matches for text: "{args.query}"\n')
    _print_results(results)
    return 0


# --------------------------------------------------------------------------- #
#  Argument parsing                                                            #
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="app.py",
        description="CPU-only OpenCV 5 CLIP image search.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    sub = p.add_subparsers(dest="command", required=True)

    # shared options
    def add_common(sp):
        sp.add_argument("--index", default=config.DEFAULT_INDEX_PATH,
                        help="Path to the .npz index cache.")

    # index
    sp_index = sub.add_parser("index", help="Build/refresh the image embedding index.")
    sp_index.add_argument("folder", help="Folder of images to index (recursive).")
    sp_index.add_argument("--image-model", default=config.DEFAULT_IMAGE_MODEL,
                          help="CLIP image encoder ONNX path.")
    sp_index.add_argument("--rebuild", action="store_true",
                          help="Ignore existing cache and re-encode everything.")
    add_common(sp_index)
    sp_index.set_defaults(func=cmd_index)

    # search-by-image
    sp_img = sub.add_parser("search-by-image", help="Search the index with a query image.")
    sp_img.add_argument("query", help="Query image path.")
    sp_img.add_argument("--topk", type=int, default=5, help="Number of results.")
    sp_img.add_argument("--image-model", default=config.DEFAULT_IMAGE_MODEL,
                        help="CLIP image encoder ONNX path.")
    add_common(sp_img)
    sp_img.set_defaults(func=cmd_search_by_image)

    # search (text)
    sp_txt = sub.add_parser("search", help="Search the index with a text query.")
    sp_txt.add_argument("query", help="Text query, e.g. \"a dog on grass\".")
    sp_txt.add_argument("--topk", type=int, default=5, help="Number of results.")
    sp_txt.add_argument("--text-model", default=config.DEFAULT_TEXT_MODEL,
                        help="CLIP text encoder ONNX path.")
    sp_txt.add_argument("--vocab", default=config.DEFAULT_VOCAB,
                        help="Tokenizer vocab.json (HF format).")
    sp_txt.add_argument("--merges", default=config.DEFAULT_MERGES,
                        help="Tokenizer merges.txt (HF format).")
    sp_txt.add_argument("--bpe-vocab", default=config.DEFAULT_BPE_VOCAB,
                        help="OpenAI gzip vocab fallback (bpe_simple_vocab_16e6.txt.gz).")
    add_common(sp_txt)
    sp_txt.set_defaults(func=cmd_search)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
