"""Locate and import the OpenCV 5 build — used here ONLY for image I/O.

Inference is onnxruntime (see package docstring); cv2 just reads/writes images
and does resizes. Resolution order: ``BIREFNET_OPENCV_ROOT`` env,
``CLIPSEARCH_OPENCV_ROOT`` env, the default ``D:\\opencv5``, then plain import.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_DEFAULT_OPENCV_ROOT = r"D:\opencv5"
_CV2_PKG_SUBPATHS = (Path("opencv") / "build" / "python", Path("build") / "python")


def _candidate_roots() -> list[Path]:
    roots: list[Path] = []
    for key in ("BIREFNET_OPENCV_ROOT", "CLIPSEARCH_OPENCV_ROOT"):
        val = os.environ.get(key)
        if val:
            roots.append(Path(val))
    roots.append(Path(_DEFAULT_OPENCV_ROOT))
    return roots


def _find_cv2_package_parent() -> Path | None:
    for root in _candidate_roots():
        for sub in _CV2_PKG_SUBPATHS:
            pkg_parent = root / sub
            if (pkg_parent / "cv2" / "__init__.py").is_file():
                return pkg_parent
    return None


def load_cv2():
    if "cv2" in sys.modules:
        return sys.modules["cv2"]
    pkg_parent = _find_cv2_package_parent()
    if pkg_parent is not None and str(pkg_parent) not in sys.path:
        sys.path.insert(0, str(pkg_parent))
    try:
        import cv2  # noqa: E402
    except ImportError as exc:  # pragma: no cover
        searched = ", ".join(str(p) for p in _candidate_roots())
        raise ImportError(
            "Could not import the OpenCV 5 'cv2' module (used for image I/O).\n"
            f"Searched roots: {searched}\n"
            "Set BIREFNET_OPENCV_ROOT, or install opencv-python."
        ) from exc
    return cv2


cv2 = load_cv2()
