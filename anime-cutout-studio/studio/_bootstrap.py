"""Make the vendored sibling packages importable, and point their model configs
at this repo's own ``models/`` folder (populated by ``tools/download_models.py``).

Importing this module has two side effects, both idempotent:

1. Put ``<repo>/vendor`` on ``sys.path`` so ``import instsam`` / ``clipsegdet`` /
   ``genderdet`` / ``tools`` resolve to the vendored copies, not any ``../sibling``.
2. Default the vendored configs' model-path env vars to ``<repo>/models`` *only
   when unset*, so an existing environment override still wins.

The vendored ``config.py`` files compute ``MODELS_DIR`` relative to their own
location — which, once copied under ``vendor/``, would point at a non-existent
``vendor/models``. Setting the env vars here fixes resolution without editing the
vendored code (which must stay byte-identical to its source).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve()
_REPO = _HERE.parents[1]                       # anime-cutout-studio/
VENDOR = _REPO / "vendor"

# This repo's own model folder (filled by tools/download_models.py). backend.py
# reads this too, so all model paths resolve from one place.
MODELS_DIR = _REPO / "models"

if str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))

# Point the vendored configs at <repo>/models. setdefault so a caller-provided
# override is never clobbered.
_DEFAULTS = {
    "INSTSAM_ENCODER": MODELS_DIR / "sam2_encoder.onnx",
    "INSTSAM_DECODER": MODELS_DIR / "sam2_decoder.onnx",
    "INSTSAM_PERSON_MODEL": MODELS_DIR / "person_detect.onnx",
    "INSTSAM_FACE_MODEL": MODELS_DIR / "face_detect.onnx",
    "INSTSAM_SEG_MODEL": MODELS_DIR / "isnetis.onnx",
    "CLIPSEG_MODEL": MODELS_DIR / "clipseg.onnx",
    "CLIPSEG_VOCAB": MODELS_DIR / "vocab.json",
    "CLIPSEG_MERGES": MODELS_DIR / "merges.txt",
}
for _key, _path in _DEFAULTS.items():
    os.environ.setdefault(_key, str(_path))
