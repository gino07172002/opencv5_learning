"""M2 verification (throwaway, not shipped) — prove the studio runs on the pip
OpenCV wheel with no local D:\\opencv5 build and no OpenCV env vars.

Faithfulness: a clean user machine has no D:\\opencv5, so cv_loader's
``_find_cv2_package_parent()`` returns None and it does a plain ``import cv2``
(the pip wheel). This machine *does* have D:\\opencv5, so we reproduce the clean
case by patching cv_loader's ``_DEFAULT_OPENCV_ROOT`` to a nonexistent path
BEFORE the module runs its top-level ``cv2 = load_cv2()`` — forcing the exact
same fallback path a clean machine takes. We do not delete or rename D:\\opencv5.
"""
import importlib.util
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
VENDOR = REPO / "vendor"
sys.path.insert(0, str(VENDOR))
sys.path.insert(0, str(REPO))

# Sanity: no OpenCV env overrides in this process.
for k in ("INSTSAM_OPENCV_ROOT", "CLIPSEARCH_OPENCV_ROOT"):
    assert k not in os.environ, f"{k} is set; test must run without it"

# --- load cv_loader with D:\opencv5 made invisible ---------------------------
# A clean machine has no D:\opencv5, so _find_cv2_package_parent() returns None and
# load_cv2() falls back to a plain `import cv2` (the pip wheel). This machine DOES
# have D:\opencv5, so we import the cv_loader source, then BEFORE it runs its
# top-level `cv2 = load_cv2()` we force the fallback: exec the module body up to the
# function defs, override the root, and clear any candidate. Simplest faithful way:
# build the spec, exec, but pre-seed the module dict so the top-level constant that
# the body assigns is immediately re-patched by wrapping load. We instead exec with
# a patched builtins-free approach: run the source with _DEFAULT_OPENCV_ROOT swapped.
import instsam  # noqa: E402  (empty package init, harmless)

_src = (VENDOR / "instsam" / "cv_loader.py").read_text(encoding="utf-8")
_src_patched = _src.replace(r'_DEFAULT_OPENCV_ROOT = r"D:\opencv5"',
                            '_DEFAULT_OPENCV_ROOT = r"Z:\\no-opencv-here"')
assert '_DEFAULT_OPENCV_ROOT = r"Z:\\no-opencv-here"' in _src_patched, "patch did not apply"
_cvl = importlib.util.module_from_spec(
    importlib.util.spec_from_loader("instsam.cv_loader", loader=None))
_cvl.__file__ = str(VENDOR / "instsam" / "cv_loader.py")
sys.modules["instsam.cv_loader"] = _cvl  # so `from .cv_loader import cv2` reuses this
exec(compile(_src_patched, _cvl.__file__, "exec"), _cvl.__dict__)

cv2 = _cvl.cv2
print("RESULT cv2 version:", cv2.__version__)
print("RESULT cv2 file:", cv2.__file__)
in_sitepkgs = "site-packages" in cv2.__file__.replace("\\", "/")
from_opencv5 = "opencv5" in cv2.__file__.lower()
print("RESULT cv2 from pip site-packages:", in_sitepkgs, "| from D:/opencv5:", from_opencv5)

# --- now exercise the four engines through this pip cv2 ---
# bootstrap sets model-path env to the monorepo (M1 behavior; M2 doesn't touch models)
from studio import _bootstrap  # noqa: E402,F401
import studio.backend as b  # noqa: E402

s = b.Studio()
s.load_image(str(REPO / "outputs" / "_src.jpg"))
s.auto_separate()
print("RESULT characters:", len(s.characters))
for c in s.characters:
    print("RESULT char", c.index, "gender=", c.gender)
print("RESULT clipseg engine:", s.clipseg is not None)
try:
    print("RESULT lama session:", s._lama() is not None)
except Exception as e:
    print("RESULT lama ERROR:", type(e).__name__, e)
