"""Export a Studio's fine parts as a layered PSD for Spine import.

Each :class:`~studio.backend.Part` becomes one Photoshop layer at its original
canvas position (alpha = its soft mask), grouped per parent character and ordered
by ``z_order``.  Spine's PSD import then reads each layer as a separate attachment
at the right place — no manual re-positioning.

Pure-python via **pytoshop** (no native deps, CPU-only, matching this toolkit).
We use *raw* (uncompressed) channel data on purpose: pytoshop 1.2.1's RLE path has
a broken ``packbits`` import, and raw round-trips cleanly in Photoshop/Spine/PIL.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from pytoshop.user.nested_layers import Group, Image, nested_layers_to_psd
from pytoshop.image_data import ImageData
from pytoshop.enums import ColorMode, Compression


def _layer_from_rgba(name: str, bgra: np.ndarray) -> Image:
    """One PSD layer covering the whole canvas. ``bgra`` is full-canvas BGRA
    (as Studio produces); the alpha channel carries the part's mask."""
    h, w = bgra.shape[:2]
    b, g, r, a = (bgra[:, :, i] for i in range(4))
    channels = {0: r, 1: g, 2: b, -1: a}        # 0/1/2 = R/G/B, -1 = alpha
    return Image(name=name, top=0, left=0, bottom=h, right=w,
                 channels=channels, color_mode=ColorMode.rgb)


def _alpha_over(dst_rgb: np.ndarray, bgra: np.ndarray) -> None:
    """Alpha-composite one BGRA layer onto ``dst_rgb`` (BGR float32) in place."""
    a = bgra[:, :, 3:4].astype(np.float32) / 255.0
    dst_rgb *= (1.0 - a)
    dst_rgb += bgra[:, :, :3].astype(np.float32) * a


def _merged_composite(studio, ordered_layers, soft: bool) -> np.ndarray:
    """Build the flattened RGB PSD preview (the 'merged image data') so PIL,
    Explorer thumbnails and non-layer-aware viewers don't show black.

    Photoshop never recomputes this on open; without it those viewers fall back
    to an empty image.  We composite every exported layer bottom-to-top (the same
    order they're drawn) over white, as a faithful flat preview.  Spine/Photoshop
    still use the individual layers, so this only affects previews."""
    h, w = studio.image_bgr.shape[:2]
    canvas = np.full((h, w, 3), 255.0, np.float32)      # white background
    for bgra in ordered_layers:
        _alpha_over(canvas, bgra)
    bgr = np.clip(canvas, 0, 255).astype(np.uint8)
    # PSD merged channels are R,G,B planes (stack of shape (3,H,W)).
    return np.stack([bgr[:, :, 2], bgr[:, :, 1], bgr[:, :, 0]], 0)


def export_parts_psd(studio, path: str | Path, soft: bool = True) -> Path:
    """Write all characters' parts to a layered PSD.

    Falls back to whole-character cutouts for any character that has no parts, so
    the file is never empty.  Returns the written path.
    """
    if studio.image_bgr is None:
        raise ValueError("no image loaded")
    h, w = studio.image_bgr.shape[:2]

    def part_to_layer(part):
        """A leaf Part -> Image; a Part with children -> a Group whose own mask is
        a base layer beneath its children (so the containment shows in the PSD)."""
        if not part.children:
            return _layer_from_rgba(part.name, studio.part_cutout_rgba(part, soft=soft))
        children = sorted(part.children, key=lambda p: p.z_order)
        # pytoshop draws list[0] on top -> reverse so highest z_order is topmost.
        layers = [part_to_layer(c) for c in reversed(children)]
        if part.prob is not None:                    # node's own mask = base layer
            layers.append(_layer_from_rgba(f"{part.name} (base)",
                                           studio.part_cutout_rgba(part, soft=soft)))
        return Group(name=part.name, layers=layers, closed=False)

    def collect_draw_order(part, out):
        """BGRA bottom-to-top: a node's own (base) mask first, then its children
        in ascending z — matching how the layers are drawn."""
        if not part.children:
            out.append(studio.part_cutout_rgba(part, soft=soft))
            return
        if part.prob is not None:
            out.append(studio.part_cutout_rgba(part, soft=soft))
        for c in sorted(part.children, key=lambda p: p.z_order):
            collect_draw_order(c, out)

    def groups_for_active(groups, draw_order):
        """Build a Group per character of the CURRENTLY ACTIVE workspace, using
        its base image for the cutouts."""
        for ch in studio.characters:
            roots = sorted(studio.parts.get(ch.index, []), key=lambda p: p.z_order)
            gname = ch.name.strip() or f"character_{ch.index}"
            if roots:
                layers = [part_to_layer(p) for p in reversed(roots)]
                for p in roots:
                    collect_draw_order(p, draw_order)
            else:
                bgra = studio.cutout_rgba(ch, soft=soft)
                draw_order.append(bgra)
                layers = [_layer_from_rgba(gname, bgra)]
            groups.append(Group(name=gname, layers=layers, closed=False))

    groups: list[Group] = []
    draw_order: list[np.ndarray] = []   # bottom-to-top, for the flat preview
    # Export EVERY workspace (main + isolated) so isolated characters aren't lost.
    # Switch active so cutouts read each workspace's own base image, then restore.
    workspaces = getattr(studio, "workspaces", None)
    if workspaces:
        keep = studio.active_idx
        try:
            for i in range(len(workspaces)):
                studio.set_active(i)
                if studio.image_bgr is not None:
                    groups_for_active(groups, draw_order)
        finally:
            studio.set_active(keep)         # always restore, even on failure
    else:
        groups_for_active(groups, draw_order)

    if not groups:
        raise ValueError("nothing to export (no characters)")

    psd = nested_layers_to_psd(
        groups, color_mode=ColorMode.rgb, size=(w, h),   # pytoshop size = (W, H)
        compression=Compression.raw,
    )
    # Attach the flattened preview so PIL / thumbnails aren't black.
    psd.image_data = ImageData(
        channels=_merged_composite(studio, draw_order, soft),
        compression=Compression.raw,
    )
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "wb") as fd:
        psd.write(fd)
    return target
