"""Default asset locations. Override via CLI flags or environment variables."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "models"


def _env_or(default: Path, key: str) -> str:
    return os.environ.get(key, str(default))


DEFAULT_CCIP_MODEL = _env_or(MODELS_DIR / "ccip_feat.onnx", "CHARDET_CCIP_MODEL")
DEFAULT_CCIP_METRICS = _env_or(MODELS_DIR / "ccip_metrics.json", "CHARDET_CCIP_METRICS")
DEFAULT_LIBRARY = _env_or(PROJECT_ROOT / "characters.npz", "CHARDET_LIBRARY")

# Detectors (reuse the sibling anime-gender-detect models if present).
# CCIP identity matching works best on FACE crops (clean identity cue); the
# face detector localizes characters and the crop is expanded to include hair.
DEFAULT_FACE_MODEL = _env_or(
    PROJECT_ROOT.parent / "anime-gender-detect" / "models" / "face_detect.onnx",
    "CHARDET_FACE_MODEL",
)
DEFAULT_PERSON_MODEL = _env_or(
    PROJECT_ROOT.parent / "anime-gender-detect" / "models" / "person_detect.onnx",
    "CHARDET_PERSON_MODEL",
)
