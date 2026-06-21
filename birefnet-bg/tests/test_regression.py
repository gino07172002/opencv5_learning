"""Regression tests for birefnet-bg.

Run:  python tests/test_regression.py   (no pytest needed)
      python -m pytest tests/

Heavy model tests are gated on the real BiRefNet ONNX being present (skipped with
a note otherwise). The finiteness guard — the whole reason this tool runs on
onnxruntime instead of cv2.dnn — is tested directly with a stub segmenter, so it
runs without any model download.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from birefnetbg import config                                   # noqa: E402
from birefnetbg.cv_loader import cv2                            # noqa: E402
from birefnetbg.segmenter import (                             # noqa: E402
    BgResult, BiRefNetSegmenter, cutout, cutout_rgba, mask_png,
)

PY = sys.executable
MODEL = Path(config.DEFAULT_MODEL)
HAVE_MODEL = MODEL.is_file()


def _run(*args):
    return subprocess.run([PY, *args], cwd=ROOT, capture_output=True,
                          encoding="utf-8", errors="replace")


# --------------------------------------------------------------------------- #
#  finiteness guard — runs WITHOUT the real model (stub session)
# --------------------------------------------------------------------------- #
class _StubSeg(BiRefNetSegmenter):
    """Bypass __init__/onnxruntime; inject a fake forward that returns `logits`."""
    def __init__(self, logits):
        self._logits = logits
        class _S:
            def __init__(self, l): self._l = l
            def run(self, *_a, **_k): return [self._l.reshape(1, 1, *self._l.shape)]
        self.sess = _S(logits)
        self.input_name = "pixel_values"


def _seg_with(logits_full):
    s = _StubSeg(logits_full)
    img = np.full((1024, 1024, 3), 128, np.uint8)
    return s.segment(img)


def test_guard_rejects_nan_output():
    bad = np.zeros((1024, 1024), np.float32); bad[0, 0] = np.nan
    try:
        _seg_with(bad); assert False, "NaN output must be rejected"
    except ValueError as e:
        assert "non-finite" in str(e)


def test_guard_rejects_garbage_magnitude():
    # The exact cv2.dnn failure mode: ~1e27 logits.
    bad = np.full((1024, 1024), 1e27, np.float32)
    try:
        _seg_with(bad); assert False, "garbage-magnitude output must be rejected"
    except ValueError as e:
        assert "implausible" in str(e)


def test_normal_logits_accepted():
    good = np.full((1024, 1024), 5.0, np.float32)   # sigmoid(5) ~ 0.99 -> foreground
    res = _seg_with(good)
    assert res.found and res.alpha.max() > 0.9


# --------------------------------------------------------------------------- #
#  renderers (no model needed)
# --------------------------------------------------------------------------- #
def test_mask_and_rgba_renderers():
    alpha = np.zeros((20, 20), np.float32); alpha[5:15, 5:15] = 1.0
    res = BgResult(alpha=alpha, threshold=0.5, image_shape=(20, 20))
    m = mask_png(res)
    assert m.dtype == np.uint8 and set(np.unique(m)).issubset({0, 255})
    img = np.full((20, 20, 3), 100, np.uint8)
    rgba = cutout_rgba(img, res)
    assert rgba.shape == (20, 20, 4)
    assert rgba[10, 10, 3] == 255 and rgba[0, 0, 3] == 0   # fg opaque, bg transparent
    cut = cutout(img, res)
    assert cut[0, 0].max() < 100                            # background darkened


# --------------------------------------------------------------------------- #
#  CLI arg validation (no model needed for the threshold check)
# --------------------------------------------------------------------------- #
def test_cli_rejects_bad_threshold():
    r = _run("removebg.py", "x.png", "--threshold", "1.5", "--no-save")
    assert r.returncode != 0 and "threshold" in (r.stderr + r.stdout).lower()


def test_cli_missing_model_errors(tmp_path):
    r = _run("removebg.py", "x.png", "--model", str(tmp_path / "nope.onnx"), "--no-save")
    assert r.returncode != 0 and "not found" in (r.stderr + r.stdout).lower()


# --------------------------------------------------------------------------- #
#  real-model end-to-end (gated on the model being downloaded)
# --------------------------------------------------------------------------- #
def test_real_model_cutout(tmp_path):
    if not HAVE_MODEL:
        print("  (skip: BiRefNet model not downloaded)")
        return
    img = np.full((256, 256, 3), 200, np.uint8)
    img[64:192, 64:192] = (40, 40, 40)                     # a dark square subject
    p = tmp_path / "x.png"
    cv2.imwrite(str(p), img)
    out = tmp_path / "out"
    r = _run("removebg.py", str(p), "--alpha", "--out-dir", str(out))
    assert r.returncode == 0, r.stderr
    rgba = cv2.imread(str(out / "x_rgba.png"), cv2.IMREAD_UNCHANGED)
    assert rgba.shape[2] == 4


def test_real_model_batch_nonzero_on_unreadable(tmp_path):
    if not HAVE_MODEL:
        print("  (skip: BiRefNet model not downloaded)")
        return
    d = tmp_path / "in"; (d / "sub").mkdir(parents=True)
    cv2.imwrite(str(d / "a.png"), np.full((64, 64, 3), 150, np.uint8))
    (d / "sub" / "b.png").write_bytes(b"corrupt")          # unreadable
    r = _run("removebg.py", str(d), "--batch", "--out-dir", str(tmp_path / "o"))
    assert r.returncode == 2, "batch with unreadable image must exit 2"


def _run_all():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    import tempfile, inspect as _ins
    for fn in fns:
        try:
            if _ins.signature(fn).parameters:
                with tempfile.TemporaryDirectory() as d:
                    fn(Path(d))
            else:
                fn()
            print(f"PASS {fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{'ALL PASSED' if failed == 0 else f'{failed} FAILED'} ({len(fns)} tests)"
          + ("" if HAVE_MODEL else "  [real-model tests skipped: model not present]"))
    return failed


if __name__ == "__main__":
    raise SystemExit(_run_all())
