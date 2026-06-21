"""Final h-scene generator: man insertion (translate) + thigh swing (rotate) +
girl face MESH DEFORM (mouth open/close + blink), 4 phased animations.

girl_full is a fine grid MESH so we can deform facial verts; man_body + girl_thigh
stay rigid region attachments (man slides, thigh rotates). Facial feature pixel
positions are mapped to the nearest mesh vertices and pushed to animate.
"""
from __future__ import annotations
import json
import math
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

from spine_mesh import W, H, CX, CY, grid_mesh, n_verts, deform_key, mesh_attachment

ROOT = Path(__file__).resolve().parents[1]
P2 = ROOT / "outputs" / "parts2"
META = json.loads((P2 / "parts.json").read_text())
GODOT = Path(r"D:/opencvTest/godot-character-demo/assets/spine")
OUT = GODOT / "hmissionary3.spine.json"
AX, AY = META["insert_axis"]
COLS, ROWS = 16, 12
NV = n_verts(COLS, ROWS)

# facial features in IMAGE px (read off the grid-labeled face zoom)
MOUTH = (250, 245)      # open mouth center
EYE_L = (245, 152)
EYE_R = (300, 150)
# body / head anchors (image px) for the thrust-driven sway
HEAD = (245, 150)       # head center -> nods/rocks
CHEST = (340, 300)      # chest -> jiggles
BELLY = (470, 430)      # lower belly near the join -> pushed by thrust


def alpha_center(png):
    a = np.array(Image.open(png).convert("RGBA"))[:, :, 3]
    ys, xs = np.where(a > 8)
    return float(xs.mean()), float(ys.mean())


C = {n: alpha_center(P2 / f"{n}.png") for n in META["parts"]}
HIP = META["parts"]["girl_thigh"]["pivot"]
VERTS, UVS, TRIS, _ = grid_mesh(COLS, ROWS)


def vert_xy(i):                 # local Y-up px of vertex i
    return VERTS[2 * i], VERTS[2 * i + 1]


def img_to_local(px, py):       # image px -> attachment local Y-up
    return px - CX, CY - py


def nearest_verts(px, py, radius):
    lx, ly = img_to_local(px, py)
    out = []
    for i in range(NV):
        vx, vy = vert_xy(i)
        d = math.hypot(vx - lx, vy - ly)
        if d <= radius:
            out.append((i, d))
    return out


def feature_offsets(t, mouth_open, blink):
    """Per-vertex (dx,dy) Y-up offsets for the current mouth/eye state."""
    offs = [(0.0, 0.0)] * NV
    # mouth: open = push the lower-jaw verts DOWN (y-up: negative). Only verts
    # BELOW the mouth center move, so the jaw drops (a clear open/close).
    mlx, mly = img_to_local(*MOUTH)
    for i, d in nearest_verts(*MOUTH, 55):
        vx, vy = vert_xy(i)
        if vy <= mly:                       # below mouth (y-up: smaller y)
            w = max(0.0, 1.0 - d / 55)
            offs[i] = (offs[i][0], offs[i][1] - 40 * mouth_open * w)
    # blink: collapse eye verts toward the eye line (squeeze shut)
    for (ex, ey) in (EYE_L, EYE_R):
        elx, ely = img_to_local(ex, ey)
        for i, d in nearest_verts(ex, ey, 30):
            w = max(0.0, 1.0 - d / 30)
            vx, vy = vert_xy(i)
            offs[i] = (offs[i][0], offs[i][1] + (ely - vy) * blink * w)
    return offs


def add_body_sway(offs, thrust):
    """Localized RECEIVING reactions on the girl — NOT a whole-body translation
    (that read as the whole image juddering). The man is the one thrusting; the
    girl mostly stays put and only reacts where she's hit:
      thrust in [-1,1], +1 = man fully IN.
      * belly/hip at the join gets pressed IN (recoils) on a hard thrust
      * chest jiggles (vertical bounce, lagging the thrust)
      * head tilts back a little on a deep thrust
    Only verts NEAR each anchor move, with smooth falloff -> no rigid patch and
    no global drift."""
    pos = max(0.0, thrust)          # only the in-stroke presses
    # belly/hip pressed along the insertion axis (girl flesh gives a little)
    bx, by = -AX, AY                # into the body, y-up
    for i, d in nearest_verts(*BELLY, 140):
        w = (1.0 - d / 140) ** 1.5
        offs[i] = (offs[i][0] + bx * 22 * pos * w,
                   offs[i][1] + by * 22 * pos * w)
    # chest bounce: lags, so use a phase-shifted bounce (sin of thrust mapped)
    bounce = math.sin(math.asin(max(-1, min(1, thrust))) - 0.6)
    for i, d in nearest_verts(*CHEST, 130):
        w = (1.0 - d / 130) ** 1.5
        offs[i] = (offs[i][0], offs[i][1] - 22 * bounce * w)
    # head tilts back a touch on deep thrusts (pleasure), small + localized
    for i, d in nearest_verts(*HEAD, 120):
        w = (1.0 - d / 120) ** 1.5
        offs[i] = (offs[i][0] - 10 * pos * w, offs[i][1] + 6 * pos * w)
    return offs


def face_deform_keys(cycles, dur):
    """Body shoves + chest jiggle + head rock with each thrust; mouth pulses
    open; one blink mid-loop."""
    keys = []
    steps = max(20, int(cycles * 12))
    for i in range(steps + 1):
        t = dur * i / steps
        ph = i / steps
        thrust = math.sin(2 * math.pi * cycles * ph)              # -1..1
        mouth = 0.5 + 0.5 * thrust                                # opens on push
        blink = 1.0 if (0.45 < ph < 0.52) else 0.0
        offs = feature_offsets(t, mouth, blink)
        offs = add_body_sway(offs, thrust)
        keys.append(deform_key(t, offs))
    return keys


# ---- rigid piston / thigh (same as v2) ----
def slide(depth):
    return round(AX * depth, 2), round(-AY * depth, 2)


def man_keys(cycles, dur, depth, tremor=0.0, hold=False):
    keys = []
    steps = max(10, int(cycles * 10))
    for i in range(steps + 1):
        t = dur * i / steps
        d = (math.sin(2 * math.pi * cycles * (i / steps)) * 0.5 + 0.5) * depth
        if tremor:
            d += tremor * math.sin(2 * math.pi * cycles * 6 * (i / steps))
        x, y = slide(d)
        keys.append({"time": round(t, 4), "x": x, "y": y})
    if hold:
        x, y = slide(depth); keys.append({"time": round(dur + 0.3, 4), "x": x, "y": y})
    return keys


def thigh_keys(cycles, dur, swing):
    keys = []
    steps = max(10, int(cycles * 10))
    for i in range(steps + 1):
        t = dur * i / steps
        d = swing * (math.sin(2 * math.pi * cycles * (i / steps)) * 0.5 + 0.5)
        keys.append({"time": round(t, 4), "angle": round(-d, 2)})
    return keys


def anim(cycles, dur, depth, swing, tremor=0.0, hold=False):
    # swing kept for signature compat; thigh patch removed (it was a visible
    # square). All girl motion is now smooth mesh deform.
    return {
        "bones": {
            "man_root": {"translate": man_keys(cycles, dur, depth, tremor, hold)},
        },
        "deform": {"default": {"girl_full": {
            "girl_full": face_deform_keys(cycles, dur)}}},
    }


def bones():
    return [
        {"name": "root", "x": 0, "y": 0},
        {"name": "girl_full", "parent": "root", "x": CX, "y": H - CY},
        {"name": "man_root", "parent": "root", "x": CX, "y": H - CY},
        {"name": "man_body", "parent": "man_root", "x": 0, "y": 0},
    ]


def main():
    GODOT.mkdir(parents=True, exist_ok=True)
    for n in META["parts"]:
        shutil.copyfile(P2 / f"{n}.png", GODOT / f"{n}.png")
    slots = [
        {"name": "man_body", "bone": "man_body", "attachment": "man_body"},
        {"name": "girl_full", "bone": "girl_full", "attachment": "girl_full"},
    ]
    skin = {
        "man_body": {"man_body": {"path": "man_body.png", "x": 0, "y": 0,
                                  "width": W, "height": H}},
        "girl_full": {"girl_full": mesh_attachment("girl_full.png", COLS, ROWS)},
    }
    spine = {
        "skeleton": {"width": W, "height": H, "images": "./", "spine": "4.2"},
        "bones": bones(),
        "slots": slots,
        "skins": [{"name": "default", "attachments": skin}],
        "animations": {
            # bigger depth = man clearly drives in/out; faster cadence builds up
            "1_insert":  anim(1,  1.6, depth=110, swing=10, hold=True),
            "2_thrust":  anim(5,  2.0, depth=100, swing=8),
            "3_speedup": anim(9,  1.8, depth=88,  swing=6),
            "4_climax":  anim(14, 1.8, depth=80,  swing=5, tremor=8, hold=True),
        },
    }
    OUT.write_text(json.dumps(spine, indent=1))
    print("wrote", OUT, "mesh verts:", NV)
    print("animations:", list(spine["animations"].keys()))


if __name__ == "__main__":
    main()
