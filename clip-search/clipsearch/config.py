"""Default asset locations. Override via CLI flags or environment variables."""

from __future__ import annotations

import os
from pathlib import Path

# Project root = parent of this package.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "models"


def _env_or(default: Path, env_key: str) -> str:
    return os.environ.get(env_key, str(default))


# CLIP image encoder ONNX. Default name matches a ViT-B/32 export.
DEFAULT_IMAGE_MODEL = _env_or(
    MODELS_DIR / "clip_image_encoder.onnx", "CLIPSEARCH_IMAGE_MODEL"
)

# Optional text-search assets (graceful-degrade if absent).
DEFAULT_TEXT_MODEL = _env_or(
    MODELS_DIR / "clip_text_encoder.onnx", "CLIPSEARCH_TEXT_MODEL"
)
# HuggingFace tokenizer assets (Xenova/clip-vit-base-patch32 ships these).
DEFAULT_VOCAB = _env_or(MODELS_DIR / "vocab.json", "CLIPSEARCH_VOCAB")
DEFAULT_MERGES = _env_or(MODELS_DIR / "merges.txt", "CLIPSEARCH_MERGES")
# Optional OpenAI gzip vocab fallback.
DEFAULT_BPE_VOCAB = _env_or(
    MODELS_DIR / "bpe_simple_vocab_16e6.txt.gz", "CLIPSEARCH_BPE_VOCAB"
)

DEFAULT_INDEX_PATH = _env_or(PROJECT_ROOT / "image_index.npz", "CLIPSEARCH_INDEX")
