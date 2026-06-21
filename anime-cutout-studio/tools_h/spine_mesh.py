"""Helpers to build Spine mesh attachments + deform timelines for full-canvas
layers, consumed by the extended Godot importer.

A layer is the full 1152x768 canvas placed centered on its bone (canvas center).
So mesh vertices live in attachment-local space = pixel coords minus canvas
center, in Spine Y-UP (so up is +y). UVs are normalized 0..1.
"""
from __future__ import annotations
import math

W, H = 1152, 768
CX, CY = W / 2, H / 2


def grid_mesh(cols: int, rows: int):
    """Return (vertices_flat_yup, uvs_flat, triangles, grid_index_fn).

    vertices: flat [x,y,...] in attachment-local Y-up px.
    uvs: flat [u,v,...] normalized.
    triangles: index list.
    """
    verts = []
    uvs = []
    for r in range(rows + 1):
        for c in range(cols + 1):
            px = W * c / cols
            py = H * r / rows
            # local, Y-up: x = px - CX ; y = CY - py  (flip)
            verts += [px - CX, CY - py]
            uvs += [c / cols, r / rows]
    tris = []
    def vid(c, r): return r * (cols + 1) + c
    for r in range(rows):
        for c in range(cols):
            a, b = vid(c, r), vid(c + 1, r)
            d, e = vid(c, r + 1), vid(c + 1, r + 1)
            tris += [a, b, d, b, e, d]
    return verts, uvs, tris, vid


def n_verts(cols, rows):
    return (cols + 1) * (rows + 1)


def deform_key(time, offsets_xy):
    """offsets_xy: list of (dx,dy) per vertex in Y-up px. -> Spine deform key."""
    flat = []
    for dx, dy in offsets_xy:
        flat += [round(dx, 2), round(dy, 2)]
    return {"time": round(time, 4), "offset": 0, "vertices": flat,
            "curve": "linear"}


def mesh_attachment(path, cols, rows):
    v, uv, tris, _ = grid_mesh(cols, rows)
    return {
        "type": "mesh", "path": path,
        "uvs": uv, "triangles": tris, "vertices": v,
        "hull": (cols + 1) * 2 + (rows - 1) * 2,
        "width": W, "height": H,
    }
