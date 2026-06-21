"""Minimal Spine JSON with ONE mesh attachment + a squash deform animation,
to validate the extended importer's mesh-deform path end to end.
"""
from __future__ import annotations
import json
import math
from pathlib import Path

from spine_mesh import (W, H, CX, CY, grid_mesh, n_verts, deform_key,
                        mesh_attachment)

GODOT = Path(r"D:/opencvTest/godot-character-demo/assets/spine")
OUT = GODOT / "hmesh_test.spine.json"
COLS, ROWS = 6, 6


def squash_offsets(amount):
    """Per-vertex offsets: squash vertically + bulge horizontally near center."""
    v, _, _, _ = grid_mesh(COLS, ROWS)
    offs = []
    for i in range(0, len(v), 2):
        x, y = v[i], v[i + 1]            # local Y-up px
        nx, ny = x / (W / 2), y / (H / 2)
        falloff = max(0.0, 1.0 - (abs(nx) + abs(ny)) * 1.4)
        offs.append((nx * 70 * amount * falloff, -abs(ny) * 50 * amount * falloff))
    return offs


def main():
    dur = 1.2
    steps = 12
    keys = []
    for i in range(steps + 1):
        t = dur * i / steps
        amt = math.sin(2 * math.pi * (i / steps))   # in/out squash
        keys.append(deform_key(t, squash_offsets(amt)))

    spine = {
        "skeleton": {"width": W, "height": H, "images": "./", "spine": "4.2"},
        "bones": [
            {"name": "root", "x": 0, "y": 0},
            {"name": "girl_full", "parent": "root", "x": CX, "y": H - CY},
        ],
        "slots": [{"name": "girl_full", "bone": "girl_full",
                   "attachment": "girl_full"}],
        "skins": [{"name": "default", "attachments": {
            "girl_full": {"girl_full": mesh_attachment("girl_full.png", COLS, ROWS)}
        }}],
        "animations": {
            "squash": {"deform": {"default": {"girl_full": {"girl_full": keys}}}},
        },
    }
    OUT.write_text(json.dumps(spine, indent=1))
    print("wrote", OUT, "verts:", n_verts(COLS, ROWS), "deform keys:", len(keys))


if __name__ == "__main__":
    main()
