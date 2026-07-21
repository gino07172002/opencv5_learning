"""Serialize a Studio Character / Part subtree to a ``.spinetree.json`` sidecar.

This is the drag-out transport for "drag a part onto the D:/claude editor canvas
→ it becomes a bone tree + slots". A tkinter window can't originate a browser
drag carrying arbitrary metadata, but a Chromium canvas *will* reliably receive
``dataTransfer.files`` on drop — so we write a self-contained JSON file (cutout
PNGs inlined as base64) and let the drag hand the browser that file. The editor
recognizes the ``.spinetree.json`` extension and walks the tree instead of
importing one flat image.

Format spec: ``docs/SPINETREE_FORMAT.md``. Pure numpy + the OpenCV 5 build
already used across the toolkit — no new heavy deps.
"""
from __future__ import annotations

import base64
import json
import tempfile
from pathlib import Path

import numpy as np

from . import _bootstrap  # noqa: F401  (puts vendor/ on sys.path)
from instsam.cv_loader import cv2                    # the OpenCV 5 build
from .backend import Character, Part


def _alpha_bbox(bgra: np.ndarray, thr: int = 0) -> tuple[int, int, int, int] | None:
    """Tight bbox (x0,y0,x1,y1) of pixels with alpha > ``thr``, or None if none."""
    a = bgra[:, :, 3]
    ys, xs = np.where(a > thr)
    if xs.size == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def _png_layer(bgra: np.ndarray) -> dict | None:
    """Crop a full-canvas BGRA cutout to its alpha bbox and encode it.

    Returns ``{image, origin:[x,y], size:[w,h]}`` where ``origin`` is the crop's
    top-left in full-image pixels (so the importer can place the tight PNG back
    at the right spot), or ``None`` if fully transparent (a pure group node)."""
    if bgra is None or bgra.shape[2] < 4:
        return None
    bbox = _alpha_bbox(bgra)
    if bbox is None:
        return None
    x0, y0, x1, y1 = bbox
    crop = bgra[y0:y1, x0:x1]                          # tight, no wasted canvas
    ok, buf = cv2.imencode(".png", crop)              # cv2 writes BGRA correctly
    if not ok:
        return None
    url = "data:image/png;base64," + base64.b64encode(buf.tobytes()).decode("ascii")
    return {"image": url, "origin": [x0, y0], "size": [x1 - x0, y1 - y0]}


def _bbox_center(bbox: tuple[int, int, int, int] | None,
                 fallback: tuple[float, float]) -> list[float]:
    if not bbox:
        return [float(fallback[0]), float(fallback[1])]
    x0, y0, x1, y1 = bbox
    return [(x0 + x1) / 2.0, (y0 + y1) / 2.0]


def _apply_layer(node: dict, layer: dict | None) -> dict:
    """Merge a ``_png_layer`` result (image/origin/size) into ``node``."""
    if layer is None:
        node["image"] = None
        node["imageOrigin"] = None
        node["imageSize"] = None
    else:
        node["image"] = layer["image"]
        node["imageOrigin"] = layer["origin"]
        node["imageSize"] = layer["size"]
    return node


def _part_node(studio, part: Part, soft: bool) -> dict:
    """One Part → a spinetree node (recurses into children)."""
    bbox = studio._clip_bbox(part.prob) if part.prob is not None else None
    h, w = studio.image_bgr.shape[:2]
    node = {
        "name": part.name or "part",
        "kind": "part",
        "pivot": _bbox_center(bbox, (w / 2.0, h / 2.0)),
        "bbox": list(bbox) if bbox else None,
        "z_order": int(part.z_order),
        "children": [
            _part_node(studio, c, soft)
            for c in sorted(part.children, key=lambda p: p.z_order)
        ],
    }
    _apply_layer(node, _png_layer(studio.part_cutout_rgba(part, soft=soft)))
    return node


def build_spinetree(studio, root, soft: bool = True) -> dict:
    """Build the spinetree dict for a dragged ``root`` (a Character or a Part).

    * A **Part** (with its subtree) exports as-is.
    * A **Character** exports as a container node; if it has root parts they
      become its children, otherwise the character's own cutout becomes its
      (leaf) image so a bare character still drops as one slot.
    """
    if studio.image_bgr is None:
        raise ValueError("no image loaded")
    h, w = studio.image_bgr.shape[:2]

    if isinstance(root, Part):
        node = _part_node(studio, root, soft)
    elif isinstance(root, Character):
        roots = sorted(studio.parts.get(root.index, []), key=lambda p: p.z_order)
        node = {
            "name": root.name.strip() or f"character_{root.index}",
            "kind": "character",
            "pivot": _bbox_center(
                studio._clip_bbox(root.prob) if root.prob is not None else None,
                (w / 2.0, h / 2.0)),
            "bbox": list(studio._clip_bbox(root.prob)) if root.prob is not None else None,
            "z_order": 0,
            "children": [_part_node(studio, p, soft) for p in roots],
        }
        # No parts → the character itself is the drawable (one slot, no group).
        _apply_layer(node, None if roots
                     else _png_layer(studio.cutout_rgba(root, soft=soft)))
    else:
        raise TypeError(f"cannot export {type(root).__name__} as spinetree")

    return {
        "format": "spinetree",
        "version": 2,                       # v2: tight-cropped layers + origin/size
        "source": {"width": int(w), "height": int(h)},
        "root": node,
    }


def _safe_slug(name: str) -> str:
    keep = "".join(c if (c.isalnum() or c in "-_") else "_" for c in (name or "part"))
    return keep.strip("_") or "part"


def _flatten_composite_bgra(studio, root, soft: bool) -> np.ndarray | None:
    """Composite a dragged root (Character or Part subtree) into ONE full-canvas
    BGRA, then it's cropped by the caller. Children draw over the parent by
    z_order — a plain flattened cutout for pasting into paint apps."""
    h, w = studio.image_bgr.shape[:2]
    out = np.zeros((h, w, 4), np.uint8)

    def over(dst: np.ndarray, src: np.ndarray) -> None:
        a = src[:, :, 3:4].astype(np.float32) / 255.0
        dst[:, :, :3] = (src[:, :, :3].astype(np.float32) * a
                         + dst[:, :, :3].astype(np.float32) * (1 - a)).astype(np.uint8)
        dst[:, :, 3] = np.maximum(dst[:, :, 3], src[:, :, 3])

    def draw_part(part: Part) -> None:
        if part.prob is not None:
            over(out, studio.part_cutout_rgba(part, soft=soft))
        for c in sorted(part.children, key=lambda p: p.z_order):
            draw_part(c)

    if isinstance(root, Part):
        draw_part(root)
    elif isinstance(root, Character):
        roots = sorted(studio.parts.get(root.index, []), key=lambda p: p.z_order)
        if roots:
            for p in roots:
                draw_part(p)
        elif root.prob is not None:
            over(out, studio.cutout_rgba(root, soft=soft))
    if not np.any(out[:, :, 3]):
        return None
    return out


def write_cutout_png_tempfile(studio, root, soft: bool = True) -> Path | None:
    """Write a TIGHT-CROPPED flattened PNG of the dragged root to the temp dir.

    This is the image that drops into ordinary paint apps (Paint, Krita, …): a
    normal RGBA PNG sized to the content's bbox, no full-canvas transparency.
    Returns None if there's nothing drawable."""
    bgra = _flatten_composite_bgra(studio, root, soft=soft)
    if bgra is None:
        return None
    bbox = _alpha_bbox(bgra)
    if bbox is None:
        return None
    x0, y0, x1, y1 = bbox
    crop = bgra[y0:y1, x0:x1]
    slug = _safe_slug(getattr(root, "name", "") or "part")
    fd, name = tempfile.mkstemp(prefix=f"{slug}_", suffix=".png")
    import os
    os.close(fd)
    cv2.imwrite(name, crop)
    return Path(name)


def write_spinetree_tempfile(studio, root, soft: bool = True) -> Path:
    """Serialize ``root`` to a fresh ``*.spinetree.json`` in the temp dir and
    return its path — the drag source hands this file to the browser."""
    data = build_spinetree(studio, root, soft=soft)
    slug = _safe_slug(data["root"]["name"])
    fd, name = tempfile.mkstemp(prefix=f"{slug}_", suffix=".spinetree.json")
    path = Path(name)
    with open(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    return path
