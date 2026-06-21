"""Locate and import the OpenCV 5 build (CPU-only, local build, not pip).

Resolution order: ``AOI_OPENCV_ROOT`` env, ``CLIPSEARCH_OPENCV_ROOT`` env,
the default ``D:\\opencv5``, then a plain ``import cv2``.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_DEFAULT_OPENCV_ROOT = r"D:\opencv5"
_CV2_PKG_SUBPATHS = (Path("opencv") / "build" / "python", Path("build") / "python")


def _candidate_roots() -> list[Path]:
    roots: list[Path] = []
    for key in ("AOI_OPENCV_ROOT", "CLIPSEARCH_OPENCV_ROOT"):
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
            "Could not import the OpenCV 5 'cv2' module.\n"
            f"Searched roots: {searched}\n"
            "Set AOI_OPENCV_ROOT to your OpenCV 5 install root, or "
            "install opencv-python."
        ) from exc
    return cv2


cv2 = load_cv2()


def require_opencv5(min_major: int = 5) -> str:
    """Assert the loaded cv2 is OpenCV >= min_major.

    The [OpenCV5-DNN] half is labeled as exercising OpenCV 5; this guards against
    a fallback wheel (e.g. opencv-python 4.x) being silently used under that label.
    Returns the version string.
    """
    ver = cv2.__version__
    try:
        major = int(ver.split(".")[0])
    except (ValueError, IndexError):
        major = -1
    if major < min_major:
        raise RuntimeError(
            f"[OpenCV5-DNN] requires OpenCV >= {min_major}, but loaded cv2 is {ver}. "
            "Point AOI_OPENCV_ROOT at an OpenCV 5 build, or pass --no-dnn for the "
            "classic-only ([CLASSIC]) pipeline (which works on OpenCV 4 too)."
        )
    return ver
