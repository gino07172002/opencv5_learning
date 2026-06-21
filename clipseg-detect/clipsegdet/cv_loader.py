"""Locate and import the OpenCV 5 build (CPU-only, local build, not pip).

The prebuilt ``cv2`` package ships inside the OpenCV 5 build tree; we add it to
``sys.path`` before importing. Resolution order for the OpenCV root:

    1. ``CLIPSEG_OPENCV_ROOT`` env var (this project)
    2. ``CLIPSEARCH_OPENCV_ROOT`` env var (shared with the clip-search project)
    3. The default ``D:\\opencv5`` location
    4. A plain ``import cv2`` (in case a pip wheel is installed)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_DEFAULT_OPENCV_ROOT = r"D:\opencv5"

# cv2 *package* dir (containing __init__.py) relative to the OpenCV root.
_CV2_PKG_SUBPATHS = (
    Path("opencv") / "build" / "python",
    Path("build") / "python",
)


def _candidate_roots() -> list[Path]:
    roots: list[Path] = []
    for key in ("CLIPSEG_OPENCV_ROOT", "CLIPSEARCH_OPENCV_ROOT"):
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
    """Import and return ``cv2`` from the OpenCV 5 build."""
    if "cv2" in sys.modules:
        return sys.modules["cv2"]

    pkg_parent = _find_cv2_package_parent()
    if pkg_parent is not None and str(pkg_parent) not in sys.path:
        sys.path.insert(0, str(pkg_parent))

    try:
        import cv2  # noqa: E402
    except ImportError as exc:  # pragma: no cover - environment dependent
        searched = ", ".join(str(p) for p in _candidate_roots())
        raise ImportError(
            "Could not import the OpenCV 5 'cv2' module.\n"
            f"Searched roots: {searched}\n"
            "Set CLIPSEG_OPENCV_ROOT to your OpenCV 5 install root (the folder "
            "containing 'opencv\\build\\python\\cv2'), or install opencv-python."
        ) from exc

    return cv2


cv2 = load_cv2()
