"""Make the vendored sibling packages importable, and point their model configs
at the original monorepo assets (temporary — M3 switches these to this repo's own
``models/`` + a one-shot download script).

Importing this module has two side effects, both idempotent:

1. Put ``<repo>/vendor`` on ``sys.path`` so ``import instsam`` / ``clipsegdet`` /
   ``genderdet`` / ``tools`` resolve to the vendored copies, not any ``../sibling``.
2. Default the vendored configs' model-path env vars to the monorepo's model
   folders *only when unset*, so an existing environment override still wins.

The vendored ``config.py`` files compute ``MODELS_DIR`` relative to their own
location — which, once copied under ``vendor/``, would point at a non-existent
``vendor/models``. Setting the env vars here restores the original resolution
without editing the vendored code (which must stay byte-identical to its source).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve()
_REPO = _HERE.parents[1]                       # anime-cutout-studio/
VENDOR = _REPO / "vendor"

# The monorepo root that still holds the downloaded model files (M1: unchanged).
MONOREPO_ROOT = _REPO.parent                   # d:\opencvTest

if str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))

# Point the vendored configs at the monorepo's existing model files. setdefault
# so a caller-provided override is never clobbered.
_INSTSAM_MODELS = MONOREPO_ROOT / "anime-instance-sam" / "models"
_GENDER_MODELS = MONOREPO_ROOT / "anime-gender-detect" / "models"
_SEG_MODELS = MONOREPO_ROOT / "anime-seg-detect" / "models"
_CLIPSEG_MODELS = MONOREPO_ROOT / "clipseg-detect" / "models"

_DEFAULTS = {
    "INSTSAM_ENCODER": _INSTSAM_MODELS / "sam2_encoder.onnx",
    "INSTSAM_DECODER": _INSTSAM_MODELS / "sam2_decoder.onnx",
    "INSTSAM_PERSON_MODEL": _GENDER_MODELS / "person_detect.onnx",
    "INSTSAM_FACE_MODEL": _GENDER_MODELS / "face_detect.onnx",
    "INSTSAM_SEG_MODEL": _SEG_MODELS / "isnetis.onnx",
    "CLIPSEG_MODEL": _CLIPSEG_MODELS / "clipseg.onnx",
    "CLIPSEG_VOCAB": _CLIPSEG_MODELS / "vocab.json",
    "CLIPSEG_MERGES": _CLIPSEG_MODELS / "merges.txt",
}
for _key, _path in _DEFAULTS.items():
    os.environ.setdefault(_key, str(_path))
