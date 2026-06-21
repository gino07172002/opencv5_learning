"""Default asset locations. Override via CLI flags or environment variables."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "models"


def _env_or(default: Path, key: str) -> str:
    return os.environ.get(key, str(default))


# Default = the general BiRefNet_lite (verified correct under onnxruntime).
DEFAULT_MODEL = _env_or(MODELS_DIR / "birefnet_lite.onnx", "BIREFNET_MODEL")
