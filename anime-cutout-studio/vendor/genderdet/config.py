"""Default asset locations. Override via CLI flags or environment variables."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "models"


def _env_or(default: Path, key: str) -> str:
    return os.environ.get(key, str(default))


DEFAULT_PERSON_MODEL = _env_or(MODELS_DIR / "person_detect.onnx", "GENDERDET_PERSON_MODEL")
DEFAULT_FACE_MODEL = _env_or(MODELS_DIR / "face_detect.onnx", "GENDERDET_FACE_MODEL")
DEFAULT_TAGGER_MODEL = _env_or(MODELS_DIR / "wd_tagger.onnx", "GENDERDET_TAGGER_MODEL")
DEFAULT_TAGS_CSV = _env_or(MODELS_DIR / "wd_tags.csv", "GENDERDET_TAGS")

# Optional: anime-seg model for per-gender masks (reuses sibling project's model
# if present). --masks looks here.
DEFAULT_SEG_MODEL = _env_or(
    PROJECT_ROOT.parent / "anime-seg-detect" / "models" / "isnetis.onnx",
    "GENDERDET_SEG_MODEL",
)

# Optional: the anime-instance-sam sibling. When present, --masks uses its SAM2
# instance separation so per-gender masks don't bleed across overlapping bodies.
# Falls back to the plain box∩foreground method when these aren't found.
INSTANCE_SAM_ROOT = _env_or(
    PROJECT_ROOT.parent / "anime-instance-sam", "GENDERDET_INSTANCE_SAM_ROOT"
)
DEFAULT_SAM_ENCODER = _env_or(
    Path(INSTANCE_SAM_ROOT) / "models" / "sam2_encoder.onnx", "GENDERDET_SAM_ENCODER"
)
DEFAULT_SAM_DECODER = _env_or(
    Path(INSTANCE_SAM_ROOT) / "models" / "sam2_decoder.onnx", "GENDERDET_SAM_DECODER"
)
