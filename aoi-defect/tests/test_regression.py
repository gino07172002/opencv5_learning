"""Regression tests for aoi-defect — exercises REAL behavior, not test helpers.

Run:  python tests/test_regression.py     (no pytest needed)
      python -m pytest tests/             (if pytest installed)

Strategy: build a tiny *synthetic AOI dataset* on disk (a bright square "part" on
a dark background, a few good parts, one defect with a ground-truth mask), then
drive the actual CLIs (build_reference.py, inspect_part.py, evaluate.py) as
subprocesses and assert on their artifacts / exit codes. The DNN half is exercised
via a stub ONNX-free path: tests that need it build a classic-only reference
(--no-dnn) so they don't require the DINOv2 model, plus targeted unit tests for
the DNN gate / model-binding logic using a fake bundle.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aoidet.cv_loader import cv2, require_opencv5          # noqa: E402
from aoidet.fusion import fuse, render                      # noqa: E402
from aoidet.pipeline import Reference, inspect              # noqa: E402

PY = sys.executable


# --------------------------------------------------------------------------- #
#  synthetic dataset (distinct content, NOT uniform — so a wrong baseline fails)
# --------------------------------------------------------------------------- #
def _make_part(defect: tuple[int, int, int, int] | None = None, jitter=0) -> np.ndarray:
    """A 128x128 part on a BRIGHT background (like MVTec capsule, so the real
    Otsu part_mask picks the darker body). Mid-tone square body + a darker stripe;
    optional defect = a bright rectangle on the body (x,y,w,h). jitter shifts body."""
    img = np.full((128, 128, 3), 235, np.uint8)          # bright background
    x0, y0 = 30 + jitter, 30
    img[y0:y0 + 68, x0:x0 + 68] = (90, 80, 70)           # darker body
    img[y0 + 20:y0 + 28, x0:x0 + 68] = (140, 130, 120)   # a consistent stripe (texture)
    if defect:
        dx, dy, dw, dh = defect
        img[dy:dy + dh, dx:dx + dw] = (230, 230, 230)     # bright defect on the body
    return img


def _make_dataset(root: Path, n_good=8):
    good = root / "train" / "good"
    test_good = root / "test" / "good"
    test_def = root / "test" / "scratch"
    gt = root / "ground_truth" / "scratch"
    for d in (good, test_good, test_def, gt):
        d.mkdir(parents=True, exist_ok=True)
    for i in range(n_good):
        cv2.imwrite(str(good / f"{i:03d}.png"), _make_part(jitter=i % 2))
    for i in range(3):
        cv2.imwrite(str(test_good / f"{i:03d}.png"), _make_part(jitter=i % 2))
    # one defect + matching GT mask
    dbox = (50, 50, 24, 10)
    cv2.imwrite(str(test_def / "000.png"), _make_part(defect=dbox))
    m = np.zeros((128, 128), np.uint8)
    m[dbox[1]:dbox[1] + dbox[3], dbox[0]:dbox[0] + dbox[2]] = 255
    cv2.imwrite(str(gt / "000_mask.png"), m)
    return root


def _run(*args, cwd=ROOT):
    # Force UTF-8 decoding: the CLIs print non-ASCII (e.g. '…') and a cp950
    # console would otherwise crash the reader thread.
    return subprocess.run([PY, *args], cwd=cwd, capture_output=True,
                          encoding="utf-8", errors="replace")


# --------------------------------------------------------------------------- #
#  REAL end-to-end: build (classic-only) + inspect, via the CLIs
# --------------------------------------------------------------------------- #
def test_build_and_inspect_classic_only(tmp_path):
    data = _make_dataset(tmp_path / "cat")
    ref = tmp_path / "ref.npz"
    r = _run("build_reference.py", "--category", str(data), "--size", "128",
             "--no-dnn", "--out", str(ref))
    assert r.returncode == 0, r.stderr
    assert ref.is_file()
    # inspect the defect part, classic-only -> should DEFECT (dark box differs a lot)
    out = tmp_path / "out"
    r2 = _run("inspect_part.py", str(data / "test" / "scratch" / "000.png"),
              "--no-dnn", "--reference", str(ref), "--out-dir", str(out))
    assert r2.returncode == 0, r2.stderr
    assert "DEFECT" in r2.stdout
    assert (out / "000_report.json").is_file()


def test_defect_localized_clean_passes(tmp_path):
    # With DISTINCT content, the bright defect must be localized and a clean part
    # must pass — a high-contrast defect (|230-80|=150 >> floor 15) so the result
    # depends on the baseline being correct, not on a tiny margin.
    data = _make_dataset(tmp_path / "cat")
    ref_path = tmp_path / "ref.npz"
    assert _run("build_reference.py", "--category", str(data), "--size", "128",
                "--no-dnn", "--out", str(ref_path)).returncode == 0
    ref = Reference.load(ref_path, None, require_dnn=False, use_dnn=False)
    res = inspect(_make_part(defect=(50, 50, 24, 10)), ref)
    assert res.classic.mask.any(), "classic must localize the bright defect"
    assert not inspect(_make_part(), ref).classic.mask.any(), "clean part must pass"


def test_median_baseline_beats_mean_under_outliers(tmp_path):
    # Prove gray_med (median) is the baseline, not a mean: add a few good samples
    # with a bright outlier patch. The MEDIAN ignores it (stays dark) so a normal
    # part passes there; a MEAN baseline would be pulled bright and flag it.
    cat = tmp_path / "cat"
    good = cat / "train" / "good"
    good.mkdir(parents=True)
    patch = (60, 40, 16, 16)        # within the body
    n = 9
    for i in range(n):
        img = _make_part()
        if i < 3:                    # 1/3 outliers -> mean shifts, median doesn't
            x, y, w, h = patch
            img[y:y + h, x:x + w] = (240, 240, 240)
        cv2.imwrite(str(good / f"{i:03d}.png"), img)
    ref_path = tmp_path / "ref.npz"
    assert _run("build_reference.py", "--category", str(cat), "--size", "128",
                "--no-dnn", "--out", str(ref_path)).returncode == 0
    ref = Reference.load(ref_path, None, require_dnn=False, use_dnn=False)
    # gray_med over that patch should be the dark body value (~ majority), not bright
    x, y, w, h = patch
    assert ref.gray_med[y + 8, x + 8] < 150, "median baseline must ignore the outliers"
    # a normal (no-patch) part must still pass there
    assert not inspect(_make_part(), ref).classic.mask.any()


# --------------------------------------------------------------------------- #
#  REAL evaluate.py run + alignment-failure handling
# --------------------------------------------------------------------------- #
def test_evaluate_runs_and_reports(tmp_path):
    data = _make_dataset(tmp_path / "cat")
    ref = tmp_path / "ref.npz"
    assert _run("build_reference.py", "--category", str(data), "--size", "128",
                "--no-dnn", "--out", str(ref)).returncode == 0
    r = _run("evaluate.py", "--category", str(data), "--reference", str(ref), "--no-dnn")
    assert r.returncode == 0, r.stderr
    assert "MEAN (macro)" in r.stdout
    assert "alignment-failure rate" in r.stdout       # reported separately


# --------------------------------------------------------------------------- #
#  P1: build param validation + disjoint split (no IndexError, no fake split)
# --------------------------------------------------------------------------- #
def test_limit_zero_does_not_crash(tmp_path):
    data = _make_dataset(tmp_path / "cat", n_good=8)
    r = _run("build_reference.py", "--category", str(data), "--size", "128",
             "--no-dnn", "--limit", "0", "--out", str(tmp_path / "r.npz"))
    assert r.returncode == 0, r.stderr            # limit 0 = use all, not crash


def test_bad_calib_holdout_rejected(tmp_path):
    data = _make_dataset(tmp_path / "cat")
    r = _run("build_reference.py", "--category", str(data), "--size", "128",
             "--no-dnn", "--calib-holdout", "1.5", "--out", str(tmp_path / "r.npz"))
    assert r.returncode != 0 and "calib-holdout" in (r.stderr + r.stdout)


# --------------------------------------------------------------------------- #
#  P1: DNN gate + model binding (fake bundle, no real model needed)
# --------------------------------------------------------------------------- #
def _valid_roi(sz=64) -> np.ndarray:
    """A non-degenerate ROI (part in the middle, background around) so it passes
    schema validation — the validator rejects all-zero and all-one ROIs."""
    roi = np.zeros((sz, sz), np.uint8)
    roi[sz // 4:3 * sz // 4, sz // 4:3 * sz // 4] = 1
    return roi


def _fake_bundle(tmp: Path, with_bank: bool, sha: str | None = None,
                 feat_dim: int | None = None) -> Path:
    sz = 64
    kw = dict(template=np.full((sz, sz, 3), 200, np.uint8),
              gray_med=np.full((sz, sz), 200, np.float32),
              gray_std=np.full((sz, sz), 2.0, np.float32),
              roi=_valid_roi(sz), size=np.array([sz]),
              n_good=np.array([8]), build_params=np.array([json.dumps({})]))
    if with_bank:
        # non-degenerate bank (finite, unit-norm rows) so it passes the new
        # finiteness/zero-norm checks and reaches the sha/feat_dim checks.
        kw["dnn_memory"] = np.ones((8, feat_dim or 384), np.float32)
        kw["dnn_threshold"] = np.array([0.2])
        if sha is not None:
            kw["dnn_model_sha256"] = np.array([sha])
            kw["dnn_feat_dim"] = np.array([feat_dim or 384])
    p = tmp / "ref.npz"
    np.savez_compressed(p, **kw)
    return p


def test_classic_only_bundle_requires_dnn_errors(tmp_path):
    p = _fake_bundle(tmp_path, with_bank=False)
    try:
        Reference.load(p, dnn_model=None, require_dnn=True, use_dnn=True)
        assert False, "should have raised"
    except FileNotFoundError:
        pass


def test_no_dnn_forces_classic_only(tmp_path):
    p = _fake_bundle(tmp_path, with_bank=True, sha="x", feat_dim=384)
    ref = Reference.load(p, dnn_model=None, require_dnn=False, use_dnn=False)
    assert ref.dnn is None


def test_model_sha_mismatch_rejected(tmp_path):
    # Make a fake "model file" and bind the bundle to a DIFFERENT sha.
    model = tmp_path / "m.onnx"
    model.write_bytes(b"not a real model")
    p = _fake_bundle(tmp_path, with_bank=True, sha="deadbeef" * 8, feat_dim=384)
    try:
        Reference.load(p, dnn_model=str(model), require_dnn=True, use_dnn=True)
        assert False, "should reject mismatched model sha"
    except ValueError as e:
        assert "does not match" in str(e)


def test_feat_dim_mismatch_rejected(tmp_path):
    import hashlib
    model = tmp_path / "m.onnx"
    model.write_bytes(b"real-ish")
    sha = hashlib.sha256(model.read_bytes()).hexdigest()
    # bundle declares feat_dim 999 but bank is 384 wide -> corrupt
    p = _fake_bundle(tmp_path, with_bank=True, sha=sha, feat_dim=384)
    data = dict(np.load(p, allow_pickle=False))
    data["dnn_feat_dim"] = np.array([999])
    np.savez_compressed(p, **data)
    try:
        Reference.load(p, dnn_model=str(model), require_dnn=True, use_dnn=True)
        assert False, "should reject feat_dim mismatch"
    except ValueError as e:
        assert "feat_dim" in str(e)


# --------------------------------------------------------------------------- #
#  P1: full bundle schema validation rejects corrupt classic artifacts
# --------------------------------------------------------------------------- #
def _corrupt_bundle(tmp: Path, **overrides) -> Path:
    sz = 64
    kw = dict(template=np.full((sz, sz, 3), 200, np.uint8),
              gray_med=np.full((sz, sz), 200, np.float32),
              gray_std=np.full((sz, sz), 2.0, np.float32),
              roi=_valid_roi(sz), size=np.array([sz]),
              n_good=np.array([8]), build_params=np.array([json.dumps({})]))
    kw.update(overrides)
    p = tmp / "ref.npz"
    np.savez_compressed(p, **kw)
    return p


def _expect_load_error(p):
    try:
        Reference.load(p, dnn_model=None, require_dnn=False, use_dnn=False)
        return False
    except ValueError:
        return True


def test_schema_rejects_tiny_roi_broadcast(tmp_path):
    assert _expect_load_error(_corrupt_bundle(tmp_path, roi=np.ones((1, 1), np.uint8)))


def test_schema_rejects_nan_std(tmp_path):
    bad = np.full((64, 64), np.nan, np.float32)
    assert _expect_load_error(_corrupt_bundle(tmp_path, gray_std=bad))


def test_schema_rejects_all_zero_roi(tmp_path):
    assert _expect_load_error(_corrupt_bundle(tmp_path, roi=np.zeros((64, 64), np.uint8)))


def test_schema_rejects_size_mismatch(tmp_path):
    assert _expect_load_error(_corrupt_bundle(tmp_path, size=np.array([128])))


# --------------------------------------------------------------------------- #
#  P1: non-finite threshold override is rejected (CLI + inspect)
# --------------------------------------------------------------------------- #
def test_inspect_rejects_nan_threshold(tmp_path):
    p = _fake_bundle(tmp_path, with_bank=False)
    ref = Reference.load(p, None, require_dnn=False, use_dnn=False)
    for bad in (float("nan"), float("inf"), -0.1, 2.0):
        try:
            inspect(np.full((64, 64, 3), 200, np.uint8), ref, dnn_threshold=bad)
            assert False, f"should reject threshold {bad}"
        except ValueError:
            pass


def test_cli_rejects_nan_threshold(tmp_path):
    data = _make_dataset(tmp_path / "cat")
    ref = tmp_path / "ref.npz"
    assert _run("build_reference.py", "--category", str(data), "--size", "128",
                "--no-dnn", "--out", str(ref)).returncode == 0
    r = _run("inspect_part.py", str(data / "test" / "good" / "000.png"), "--no-dnn",
             "--reference", str(ref), "--no-save", "--dnn-threshold", "nan")
    assert r.returncode != 0 and "threshold" in (r.stderr + r.stdout).lower()


# --------------------------------------------------------------------------- #
#  P2: --size and --dnn-subsample validation (no raw tracebacks)
# --------------------------------------------------------------------------- #
def test_build_rejects_bad_size(tmp_path):
    data = _make_dataset(tmp_path / "cat")
    r = _run("build_reference.py", "--category", str(data), "--size", "0",
             "--no-dnn", "--out", str(tmp_path / "r.npz"))
    assert r.returncode != 0 and "size" in (r.stderr + r.stdout)


def test_build_rejects_bad_subsample(tmp_path):
    data = _make_dataset(tmp_path / "cat")
    r = _run("build_reference.py", "--category", str(data), "--size", "128",
             "--dnn-subsample", "-1", "--no-dnn", "--out", str(tmp_path / "r.npz"))
    assert r.returncode != 0 and "subsample" in (r.stderr + r.stdout)


# --------------------------------------------------------------------------- #
#  P1: evaluate marks an all-alignment-failed class N/A + nonzero exit
# --------------------------------------------------------------------------- #
def test_evaluate_incomplete_on_forced_align_fail(tmp_path):
    # Force EVERY align to fail via an env hook the CLI honors for tests.
    data = _make_dataset(tmp_path / "cat")
    ref = tmp_path / "ref.npz"
    assert _run("build_reference.py", "--category", str(data), "--size", "128",
                "--no-dnn", "--out", str(ref)).returncode == 0
    import os
    env = dict(os.environ, AOI_FORCE_ALIGN_FAIL="1")
    r = subprocess.run([PY, "evaluate.py", "--category", str(data),
                        "--reference", str(ref), "--no-dnn"],
                       cwd=ROOT, capture_output=True, encoding="utf-8",
                       errors="replace", env=env)
    assert r.returncode != 0, "all-align-fail eval must exit nonzero"
    assert "N/A" in r.stdout or "INCOMPLETE" in r.stdout


# --------------------------------------------------------------------------- #
#  P2: batch naming collision-free across subfolders (real CLI run)
# --------------------------------------------------------------------------- #
def test_batch_no_overwrite_across_subdirs(tmp_path):
    data = _make_dataset(tmp_path / "cat")
    ref = tmp_path / "ref.npz"
    assert _run("build_reference.py", "--category", str(data), "--size", "128",
                "--no-dnn", "--out", str(ref)).returncode == 0
    # test/ has good/ and scratch/ each with files; batch must keep them distinct
    out = tmp_path / "bout"
    rb = _run("inspect_part.py", str(data / "test"), "--batch", "--no-dnn",
              "--reference", str(ref), "--out-dir", str(out))
    assert rb.returncode == 0, f"clean batch should exit 0, got {rb.returncode}: {rb.stderr}"
    fused = list(out.rglob("*_fused.png"))
    n_inputs = len(list((data / "test").rglob("*.png")))
    assert len(fused) == n_inputs, f"{len(fused)} outputs for {n_inputs} inputs (overwrite!)"


def test_batch_nonzero_exit_on_align_fail(tmp_path):
    import os
    data = _make_dataset(tmp_path / "cat")
    ref = tmp_path / "ref.npz"
    assert _run("build_reference.py", "--category", str(data), "--size", "128",
                "--no-dnn", "--out", str(ref)).returncode == 0
    env = dict(os.environ, AOI_FORCE_ALIGN_FAIL="1")
    r = subprocess.run([PY, "inspect_part.py", str(data / "test"), "--batch",
                        "--no-dnn", "--reference", str(ref), "--no-save"],
                       cwd=ROOT, capture_output=True, encoding="utf-8",
                       errors="replace", env=env)
    assert r.returncode == 2, "batch with alignment failures must exit 2"


# --------------------------------------------------------------------------- #
#  fusion + alignment + macro (real functions)
# --------------------------------------------------------------------------- #
def test_render_overlap_is_green():
    img = np.zeros((40, 40, 3), np.uint8)
    cm = np.zeros((40, 40), bool); dm = np.zeros((40, 40), bool)
    cm[5:15, 5:15] = True; dm[5:15, 5:15] = True
    res = fuse(cm, dm, min_area=4)
    out = render(img, res, alpha=1.0)
    b, g, r = out[10, 10]
    assert g > 150 and r < 80 and b < 80


def test_alignment_failure_not_a_defect(tmp_path):
    p = _fake_bundle(tmp_path, with_bank=False)
    ref = Reference.load(p, None, require_dnn=False, use_dnn=False)
    import aoidet.pipeline as P
    orig = P.A.align
    P.A.align = lambda img, tmpl, verbose=False: (img, False)
    try:
        r = inspect(np.full((64, 64, 3), 50, np.uint8), ref)
        assert r.aligned_ok is False and not r.fused.is_defective
    finally:
        P.A.align = orig


def test_require_opencv5():
    assert int(require_opencv5(5).split(".")[0]) >= 5


# --------------------------------------------------------------------------- #
#  closeout round: silent-PASS artifacts + unreadable input + missing good set
# --------------------------------------------------------------------------- #
def test_nan_memory_bank_rejected(tmp_path):
    import hashlib
    model = tmp_path / "m.onnx"
    model.write_bytes(b"model-bytes")
    sha = hashlib.sha256(model.read_bytes()).hexdigest()
    p = _fake_bundle(tmp_path, with_bank=True, sha=sha, feat_dim=384)
    data = dict(np.load(p, allow_pickle=False))
    bank = data["dnn_memory"].copy()
    bank[0, 0] = np.nan                       # a single NaN poisons every cosine
    data["dnn_memory"] = bank
    np.savez_compressed(p, **data)
    try:
        Reference.load(p, dnn_model=str(model), require_dnn=True, use_dnn=True)
        assert False, "NaN memory bank must be rejected"
    except ValueError as e:
        assert "non-finite" in str(e)


def test_zero_norm_memory_row_rejected(tmp_path):
    import hashlib
    model = tmp_path / "m.onnx"
    model.write_bytes(b"model-bytes")
    sha = hashlib.sha256(model.read_bytes()).hexdigest()
    p = _fake_bundle(tmp_path, with_bank=True, sha=sha, feat_dim=384)
    data = dict(np.load(p, allow_pickle=False))
    bank = np.ones_like(data["dnn_memory"]); bank[2] = 0.0   # a zero row
    data["dnn_memory"] = bank
    np.savez_compressed(p, **data)
    try:
        Reference.load(p, dnn_model=str(model), require_dnn=True, use_dnn=True)
        assert False, "zero-norm row must be rejected"
    except ValueError as e:
        assert "zero-norm" in str(e)


def test_stored_threshold_above_one_rejected(tmp_path):
    p = _corrupt_bundle(tmp_path, dnn_threshold=np.array([1.5]))
    assert _expect_load_error(p)


def test_nan_template_rejected(tmp_path):
    bad = np.full((64, 64, 3), np.nan, np.float32)
    assert _expect_load_error(_corrupt_bundle(tmp_path, template=bad))


def test_corrupt_png_in_evaluate_fails(tmp_path):
    data = _make_dataset(tmp_path / "cat")
    ref = tmp_path / "ref.npz"
    assert _run("build_reference.py", "--category", str(data), "--size", "128",
                "--no-dnn", "--out", str(ref)).returncode == 0
    # corrupt one defect test image
    (data / "test" / "scratch" / "000.png").write_bytes(b"not a png")
    r = _run("evaluate.py", "--category", str(data), "--reference", str(ref), "--no-dnn")
    assert r.returncode != 0 and "UNREADABLE" in (r.stderr + r.stdout)


def test_missing_good_set_incomplete(tmp_path):
    data = _make_dataset(tmp_path / "cat")
    ref = tmp_path / "ref.npz"
    assert _run("build_reference.py", "--category", str(data), "--size", "128",
                "--no-dnn", "--out", str(ref)).returncode == 0
    # remove the good test set -> FPR cannot be computed -> INCOMPLETE
    for f in (data / "test" / "good").glob("*.png"):
        f.unlink()
    r = _run("evaluate.py", "--category", str(data), "--reference", str(ref), "--no-dnn")
    assert r.returncode != 0 and "INCOMPLETE" in r.stdout


def test_nan_roi_rejected(tmp_path):
    # NaN ROI must be rejected: astype(bool) would turn NaN into True and silently
    # change the inspected region.
    roi = _valid_roi(64).astype(np.float32)
    roi[0, 0] = np.nan
    assert _expect_load_error(_corrupt_bundle(tmp_path, roi=roi))


def test_nonbinary_roi_rejected(tmp_path):
    roi = _valid_roi(64).astype(np.float32)
    roi[10, 10] = 0.5                          # not {0,1}
    assert _expect_load_error(_corrupt_bundle(tmp_path, roi=roi))


def test_int64_template_rejected(tmp_path):
    # finite + in [0,255] but wrong dtype -> must be rejected (would crash cvtColor)
    tpl = np.full((64, 64, 3), 200, np.int64)
    assert _expect_load_error(_corrupt_bundle(tmp_path, template=tpl))


def test_build_unreadable_training_image_nonzero(tmp_path):
    data = _make_dataset(tmp_path / "cat", n_good=8)
    # corrupt the 2nd good training image (not the first)
    goods = sorted((data / "train" / "good").glob("*.png"))
    goods[1].write_bytes(b"not a png")
    r = _run("build_reference.py", "--category", str(data), "--size", "128",
             "--no-dnn", "--out", str(tmp_path / "r.npz"))
    assert r.returncode != 0 and "UNREADABLE" in (r.stderr + r.stdout)


def _run_all():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for fn in fns:
        try:
            import inspect as _ins
            if _ins.signature(fn).parameters:
                with tempfile.TemporaryDirectory() as d:
                    fn(Path(d))
            else:
                fn()
            print(f"PASS {fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{'ALL PASSED' if failed == 0 else f'{failed} FAILED'} ({len(fns)} tests)")
    return failed


if __name__ == "__main__":
    raise SystemExit(_run_all())
