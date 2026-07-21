"""Default asset locations. Override via CLI flags or environment variables.

This project deliberately *reuses* the detector and anime-seg models already
downloaded in the sibling projects, so you don't fetch them twice.
"""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "models"
SIBLINGS = PROJECT_ROOT.parent


def _env_or(default: Path, key: str) -> str:
    return os.environ.get(key, str(default))


# SAM2 (this project's own models/). SAM2-hiera-tiny segments overlapping
# bodies far cleaner than MobileSAM, which is what instance separation needs.
DEFAULT_SAM_ENCODER = _env_or(MODELS_DIR / "sam2_encoder.onnx", "INSTSAM_ENCODER")
DEFAULT_SAM_DECODER = _env_or(MODELS_DIR / "sam2_decoder.onnx", "INSTSAM_DECODER")

# Reused from anime-gender-detect (box prompts come from these YOLOv8 detectors).
DEFAULT_PERSON_MODEL = _env_or(
    SIBLINGS / "anime-gender-detect" / "models" / "person_detect.onnx",
    "INSTSAM_PERSON_MODEL",
)
DEFAULT_FACE_MODEL = _env_or(
    SIBLINGS / "anime-gender-detect" / "models" / "face_detect.onnx",
    "INSTSAM_FACE_MODEL",
)

# Reused from anime-seg-detect (foreground refinement to drop background bleed).
DEFAULT_SEG_MODEL = _env_or(
    SIBLINGS / "anime-seg-detect" / "models" / "isnetis.onnx",
    "INSTSAM_SEG_MODEL",
)
