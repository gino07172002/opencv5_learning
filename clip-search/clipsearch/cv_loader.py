"""Locate and import the OpenCV 5 build.

This project targets a *local* OpenCV 5 build (e.g. ``D:\\opencv5``) rather than
a pip-installed ``opencv-python``. The prebuilt ``cv2`` package ships inside the
build tree, so we add it to ``sys.path`` before importing.

Resolution order for the OpenCV root:
    1. ``CLIPSEARCH_OPENCV_ROOT`` environment variable (if set)
    2. The default ``D:\\opencv5`` location used in this project
    3. A plain ``import cv2`` (in case a pip wheel is installed)

The matching ``cv2.cpXY-win_amd64.pyd`` for the running Python version is
selected automatically.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Default OpenCV 5 install root for this project.
_DEFAULT_OPENCV_ROOT = r"D:\opencv5"

# Candidate locations of the cv2 *package* dir (the one containing __init__.py)
# relative to the OpenCV root.
_CV2_PKG_SUBPATHS = (
    Path("opencv") / "build" / "python",
    Path("build") / "python",
)


def _candidate_roots() -> list[Path]:
    roots: list[Path] = []
    env = os.environ.get("CLIPSEARCH_OPENCV_ROOT")
    if env:
        roots.append(Path(env))
    roots.append(Path(_DEFAULT_OPENCV_ROOT))
    return roots


def _find_cv2_package_parent() -> Path | None:
    """Return a directory to put on sys.path so that ``import cv2`` finds the build."""
    for root in _candidate_roots():
        for sub in _CV2_PKG_SUBPATHS:
            pkg_parent = root / sub
            if (pkg_parent / "cv2" / "__init__.py").is_file():
                return pkg_parent
    return None


def load_cv2():
    """Import and return the ``cv2`` module from the OpenCV 5 build.

    Raises:
        ImportError: if cv2 cannot be located or imported.
    """
    # If cv2 is already imported, just hand it back.
    if "cv2" in sys.modules:
        return sys.modules["cv2"]

    pkg_parent = _find_cv2_package_parent()
    if pkg_parent is not None:
        parent_str = str(pkg_parent)
        if parent_str not in sys.path:
            sys.path.insert(0, parent_str)

    try:
        import cv2  # noqa: E402
    except ImportError as exc:  # pragma: no cover - environment dependent
        searched = ", ".join(str(p) for p in _candidate_roots())
        raise ImportError(
            "Could not import the OpenCV 5 'cv2' module.\n"
            f"Searched roots: {searched}\n"
            "Set the CLIPSEARCH_OPENCV_ROOT environment variable to your OpenCV 5 "
            "install root (the folder containing 'opencv\\build\\python\\cv2'), "
            "or install opencv-python."
        ) from exc

    return cv2


# Eagerly import on module load so callers can `from clipsearch.cv_loader import cv2`.
cv2 = load_cv2()
