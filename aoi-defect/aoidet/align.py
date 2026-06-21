"""[CLASSIC] Traditional image alignment to a golden reference (OpenCV imgproc).

Pure classic computer vision — no learning. Two strategies:
  * ECC (Enhanced Correlation Coefficient) image registration — robust for the
    small translation/rotation seen in AOI fixtures.
  * ORB feature matching + homography — fallback for larger misalignment.

Aligning the part to the reference is what makes a plain difference image valid,
so this is the foundation of the [CLASSIC] defect-detection half.
"""

from __future__ import annotations

import numpy as np

from .cv_loader import cv2

TAG = "[CLASSIC]"


def to_gray(img: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img


def align_ecc(
    img: np.ndarray,
    reference: np.ndarray,
    motion: int = cv2.MOTION_EUCLIDEAN,
    iterations: int = 200,
    eps: float = 1e-5,
) -> tuple[np.ndarray, np.ndarray, bool]:
    """Align ``img`` to ``reference`` with ECC. Returns (aligned, warp, ok).

    ``motion``: cv2.MOTION_TRANSLATION / EUCLIDEAN / AFFINE / HOMOGRAPHY.
    """
    g_img = to_gray(img).astype(np.float32) / 255.0
    g_ref = to_gray(reference).astype(np.float32) / 255.0
    h, w = g_ref.shape

    if motion == cv2.MOTION_HOMOGRAPHY:
        warp = np.eye(3, 3, dtype=np.float32)
    else:
        warp = np.eye(2, 3, dtype=np.float32)

    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, iterations, eps)
    try:
        _, warp = cv2.findTransformECC(g_ref, g_img, warp, motion, criteria, None, 5)
        ok = True
    except cv2.error:
        ok = False

    if not ok:
        return img.copy(), warp, False

    if motion == cv2.MOTION_HOMOGRAPHY:
        aligned = cv2.warpPerspective(img, warp, (w, h),
                                      flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP)
    else:
        aligned = cv2.warpAffine(img, warp, (w, h),
                                 flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP)
    return aligned, warp, True


def align_orb(
    img: np.ndarray, reference: np.ndarray, max_features: int = 1000
) -> tuple[np.ndarray, np.ndarray | None, bool]:
    """Align via ORB features + homography (fallback for large misalignment)."""
    g_img, g_ref = to_gray(img), to_gray(reference)
    h, w = g_ref.shape
    orb = cv2.ORB_create(max_features)
    k1, d1 = orb.detectAndCompute(g_img, None)
    k2, d2 = orb.detectAndCompute(g_ref, None)
    if d1 is None or d2 is None or len(k1) < 4 or len(k2) < 4:
        return img.copy(), None, False
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = sorted(matcher.match(d1, d2), key=lambda m: m.distance)
    matches = matches[: max(4, int(len(matches) * 0.25))]
    if len(matches) < 4:
        return img.copy(), None, False
    src = np.float32([k1[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
    dst = np.float32([k2[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)
    H, _ = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
    if H is None:
        return img.copy(), None, False
    return cv2.warpPerspective(img, H, (w, h)), H, True


def align(img: np.ndarray, reference: np.ndarray,
          verbose: bool = False) -> tuple[np.ndarray, bool]:
    """Best-effort alignment: try ECC (euclidean), fall back to ORB.

    Returns ``(aligned_image, ok)``. ``ok=False`` means BOTH methods failed and
    the original image is returned unaligned — callers should treat the result as
    ALIGNMENT_FAILED rather than running defect detection on a misaligned part.
    """
    import os
    if os.environ.get("AOI_FORCE_ALIGN_FAIL") == "1":   # test-only fault injection
        return img.copy(), False
    aligned, _, ok = align_ecc(img, reference, motion=cv2.MOTION_EUCLIDEAN)
    if ok:
        if verbose:
            print(f"{TAG} aligned with ECC (euclidean) [imgproc]")
        return aligned, True
    aligned, _, ok = align_orb(img, reference)
    if verbose:
        print(f"{TAG} aligned with ORB+homography [imgproc]" if ok
              else f"{TAG} alignment FAILED (ECC+ORB); part not inspected")
    return aligned, ok
