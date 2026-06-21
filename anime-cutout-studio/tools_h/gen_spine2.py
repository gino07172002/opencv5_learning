"""Generate the missionary Spine JSON from the user's parts (parts2/), with
OBVIOUS insertion + real limb motion (not just sway).

Rig (image space, y-up via the importer's Y negation):
  root
   ├ girl_full         (squash/bob — chest sway)
   ├ girl_hip → girl_thigh   (thigh rotates about the hip as she's thrust into)
   └ man_root → man_body     (the PISTON: large in/out along the insertion axis)

4 animations: 1_insert, 2_thrust, 3_speedup, 4_climax — cadence rises, the man's
translate amplitude makes the in/out read clearly; the thigh swings with it.
"""
from __future__ import annotations
import json
import math
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
P2 = ROOT / "outputs" / "parts2"
META = json.loads((P2 / "parts.json").read_text())
GODOT = Path(r"D:/opencvTest/godot-character-demo/assets/spine")
OUT = GODOT / "hmissionary2.spine.json"
W, H = 1152, 768
AX, AY = META["insert_axis"]            # image-space y-down unit axis


def alpha_center(png):
    a = np.array(Image.open(png).convert("RGBA"))[:, :, 3]
    ys, xs = np.where(a > 8)
    return float(xs.mean()), float(ys.mean())


def yup(y):
    return H - y


# part centers (image px) for bone placement
C = {n: alpha_center(P2 / f"{n}.png") for n in META["parts"]}
HIP = META["parts"]["girl_thigh"]["pivot"]    # (x,y) image px

# man slides along (AX,AY); express as y-up translate deltas
def slide(depth):                # depth px along insertion axis
    return round(AX * depth, 2), round(-AY * depth, 2)   # y-up: negate AY


def man_keys(cycles, dur, depth, tremor=0.0, hold=False):
    keys = []
    steps = max(10, int(cycles * 10))
    for i in range(steps + 1):
        t = dur * i / steps
        ph = math.sin(2 * math.pi * cycles * (i / steps))
        d = (ph * 0.5 + 0.5) * depth
        if tremor:
            d += tremor * math.sin(2 * math.pi * cycles * 6 * (i / steps))
        x, y = slide(d)
        keys.append({"time": round(t, 4), "x": x, "y": y})
    if hold:
        x, y = slide(depth)
        keys.append({"time": round(dur + 0.3, 4), "x": x, "y": y})
    return keys


def thigh_keys(cycles, dur, swing):     # rotate about hip, follows the thrust
    keys = []
    steps = max(10, int(cycles * 10))
    for i in range(steps + 1):
        t = dur * i / steps
        d = swing * (math.sin(2 * math.pi * cycles * (i / steps)) * 0.5 + 0.5)
        keys.append({"time": round(t, 4), "angle": round(-d, 2)})
    return keys


def torso_keys(cycles, dur, amp):       # small bob/sway with the rhythm
    keys = []
    steps = max(10, int(cycles * 10))
    for i in range(steps + 1):
        t = dur * i / steps
        d = amp * math.sin(2 * math.pi * cycles * (i / steps))
        keys.append({"time": round(t, 4), "x": round(-AX * d * 0.4, 2),
                     "y": round(AY * d * 0.4, 2)})
    return keys


def anim(cycles, dur, depth, swing, tremor=0.0, hold=False):
    return {"bones": {
        "man_root": {"translate": man_keys(cycles, dur, depth, tremor, hold)},
        "girl_thigh": {"rotate": thigh_keys(cycles, dur, swing)},
        "girl_full": {"translate": torso_keys(cycles, dur, depth * 0.25)},
    }}


CX, CY = W / 2, H / 2          # canvas center


def bones():
    # Slot-carrying bones sit at the CANVAS CENTER so the full-canvas layer lands
    # exactly at its original position (attachment offset 0). The man slides via
    # its parent man_root; the thigh rotates via its parent girl_hip. A child
    # "geometry" bone at canvas-center carries the rotated thigh layer.
    return [
        {"name": "root", "x": 0, "y": 0},
        {"name": "girl_full", "parent": "root", "x": CX, "y": yup(CY)},
        # hip pivot at the actual hip; thigh layer hung off it but drawn at canvas
        # center via the offset so rotation pivots around the hip.
        {"name": "girl_hip", "parent": "root", "x": HIP[0], "y": yup(HIP[1])},
        {"name": "girl_thigh", "parent": "girl_hip",
         "x": CX - HIP[0], "y": yup(CY) - yup(HIP[1])},
        {"name": "man_root", "parent": "root", "x": CX, "y": yup(CY)},
        {"name": "man_body", "parent": "man_root", "x": 0, "y": 0},
    ]


def slots_and_skin():
    order = ["man_body", "girl_full", "girl_thigh"]   # back -> front
    slots = [{"name": s, "bone": s, "attachment": s} for s in order]
    skin = {}
    for s in order:
        skin[s] = {s: {"path": f"{s}.png", "x": 0, "y": 0,
                       "width": W, "height": H}}
    return slots, [{"name": "default", "attachments": skin}]


def main():
    GODOT.mkdir(parents=True, exist_ok=True)
    for n in META["parts"]:
        shutil.copyfile(P2 / f"{n}.png", GODOT / f"{n}.png")
    slots, skins = slots_and_skin()
    spine = {
        "skeleton": {"width": W, "height": H, "images": "./", "spine": "4.2"},
        "bones": bones(),
        "slots": slots,
        "skins": skins,
        "animations": {
            "1_insert":  anim(1,  1.4, depth=70, swing=10, hold=True),
            "2_thrust":  anim(4,  2.0, depth=60, swing=8),
            "3_speedup": anim(8,  2.0, depth=52, swing=6),
            "4_climax":  anim(12, 2.2, depth=48, swing=5, tremor=6, hold=True),
        },
    }
    OUT.write_text(json.dumps(spine, indent=1))
    print("wrote", OUT)
    print("part centers:", {k: (round(v[0]), round(v[1])) for k, v in C.items()})
    print("animations:", list(spine["animations"].keys()))


if __name__ == "__main__":
    main()
