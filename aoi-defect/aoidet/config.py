"""Default asset locations. Override via CLI flags or environment variables."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def _env_or(default: Path, key: str) -> str:
    return os.environ.get(key, str(default))


# MVTec capsule category by default.
DEFAULT_CATEGORY_DIR = _env_or(DATA_DIR / "capsule", "AOI_CATEGORY_DIR")
# Reference bundle (golden template + DNN memory bank) built by build_reference.py
DEFAULT_REFERENCE = _env_or(PROJECT_ROOT / "reference.npz", "AOI_REFERENCE")
# DINOv2 backbone for the [OpenCV5-DNN] half (reuse the sibling project's model).
DEFAULT_DINO_MODEL = _env_or(
    PROJECT_ROOT.parent / "dino-detect" / "models" / "dinov2_small.onnx",
    "AOI_DINO_MODEL",
)
