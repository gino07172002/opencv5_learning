"""Generate a missionary h-scene Spine JSON (4 phased animations) for the Godot
POC-A importer, using the cut limb layers as region attachments.

Animations (bone-translate piston; importer supports bones only):
  1_insert   slow single push-in, settle
  2_thrust   steady piston ~2 Hz
  3_speedup  faster piston ~4 Hz
  4_climax   fastest + tremor + a held end pose

Skeleton (lying missionary, image space 1152x768, y-up via export root):
  root
   ├ girl_body  (base, sways slightly)
   │  └ girl_head (bobs)
   └ man_rig    (the thrusting unit)
       ├ man_hips
       └ man_leg
Outputs the JSON + copies the part PNGs into the Godot assets folder.
"""
from __future__ import annotations
import json
import math
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTS = ROOT / "outputs" / "parts"
PLACE = json.loads((PARTS / "placement.json").read_text())
GODOT_SPINE = Path(r"D:/opencvTest/godot-character-demo/assets/spine")
OUT_JSON = GODOT_SPINE / "hmissionary.spine.json"

W, H = 1152, 768
FPS = 30

# part center in image space (x right, y DOWN) -> convert to y-up later
def cx(n): return PLACE[n]["x"] + PLACE[n]["w"] / 2
def cy(n): return PLACE[n]["y"] + PLACE[n]["h"] / 2


def yup(y):  # image y-down -> spine y-up about image height
    return H - y


# ---- bones --------------------------------------------------------------
# Flat rig in image space (origin top-left, y-up via yup()). Each part bone sits
# at the part's CENTER so the centered attachment lands exactly in place. The
# man_rig parent lets us drive both man parts together for the piston.
def bone_at(name, part, parent):
    return {"name": name, "parent": parent,
            "x": cx(part), "y": yup(cy(part))}


BONES = [
    {"name": "root", "x": 0, "y": 0},
    bone_at("girl_body", "girl_body", "root"),
    bone_at("girl_head", "girl_head", "root"),
    # man_rig at the hips center; man parts are children offset to their centers
    {"name": "man_rig", "parent": "root", "x": cx("man_hips"), "y": yup(cy("man_hips"))},
    {"name": "man_hips", "parent": "man_rig", "x": 0, "y": 0},
    {"name": "man_leg", "parent": "man_rig",
     "x": cx("man_leg") - cx("man_hips"),
     "y": yup(cy("man_leg")) - yup(cy("man_hips"))},
]

# ---- slots + skin attachments (region = the part PNG) -------------------
PART_OF_SLOT = {
    "man_leg": "man_leg", "girl_body": "girl_body",
    "man_hips": "man_hips", "girl_head": "girl_head",
}
# draw order back->front
SLOT_ORDER = ["man_leg", "girl_body", "man_hips", "girl_head"]
SLOTS = [{"name": s, "bone": s, "attachment": s} for s in SLOT_ORDER]


def attachments():
    skin = {}
    for s in SLOT_ORDER:
        p = PLACE[s]
        # path with .png so the Godot importer joins it directly to base dir
        skin[s] = {s: {"path": f"{s}.png", "x": 0, "y": 0,
                       "width": p["w"], "height": p["h"]}}
    return [{"name": "default", "attachments": skin}]


# ---- piston animation builder -------------------------------------------
# The man_rig drives along its in/out axis. In this lying pose the thrust is
# mostly horizontal toward the girl (-x) and a little down (+ in image = -y up).
AX, AY = -1.0, -0.25            # thrust direction (unit-ish), y-up
def norm(ax, ay):
    d = math.hypot(ax, ay) or 1.0
    return ax / d, ay / d
AX, AY = norm(AX, AY)


def piston(cycles, amp, dur, tremor=0.0, settle_at_end=False):
    """man_rig translate keys for `cycles` over `dur` secs, depth `amp` px."""
    keys = []
    steps = max(8, int(cycles * 8))
    for i in range(steps + 1):
        t = dur * i / steps
        phase = math.sin(2 * math.pi * cycles * (i / steps))
        depth = (phase * 0.5 + 0.5) * amp          # 0..amp (in only)
        if tremor:
            depth += tremor * math.sin(2 * math.pi * cycles * 6 * (i / steps))
        keys.append({"time": round(t, 4),
                     "x": round(AX * depth, 2), "y": round(AY * depth, 2)})
    if settle_at_end:
        keys.append({"time": round(dur + 0.25, 4),
                     "x": round(AX * amp, 2), "y": round(AY * amp, 2)})
    return keys


def body_sway(cycles, amp, dur):
    keys = []
    steps = max(8, int(cycles * 8))
    for i in range(steps + 1):
        t = dur * i / steps
        d = amp * math.sin(2 * math.pi * cycles * (i / steps))
        keys.append({"time": round(t, 4), "x": round(-AX * d * 0.4, 2),
                     "y": round(-AY * d * 0.4, 2)})
    return keys


def head_bob(cycles, amp, dur):
    keys = []
    steps = max(8, int(cycles * 8))
    for i in range(steps + 1):
        t = dur * i / steps
        d = amp * abs(math.sin(2 * math.pi * cycles * (i / steps)))
        keys.append({"time": round(t, 4), "x": 0, "y": round(-d, 2)})
    return keys


def make_anim(cycles, amp, dur, tremor=0.0, settle=False):
    return {"bones": {
        "man_rig": {"translate": piston(cycles, amp, dur, tremor, settle)},
        "girl_body": {"translate": body_sway(cycles, amp, dur)},
        "girl_head": {"translate": head_bob(cycles, amp * 0.4, dur)},
    }}


def main():
    GODOT_SPINE.mkdir(parents=True, exist_ok=True)
    for s in SLOT_ORDER:
        shutil.copyfile(PARTS / f"{s}.png", GODOT_SPINE / f"{s}.png")

    spine = {
        "skeleton": {"width": W, "height": H, "images": "./", "spine": "4.2"},
        "bones": BONES,
        "slots": SLOTS,
        "skins": attachments(),
        "animations": {
            "1_insert":  make_anim(cycles=1,  amp=30, dur=1.2, settle=True),
            "2_thrust":  make_anim(cycles=4,  amp=26, dur=2.0),
            "3_speedup": make_anim(cycles=8,  amp=22, dur=2.0),
            "4_climax":  make_anim(cycles=12, amp=20, dur=2.0, tremor=4, settle=True),
        },
    }
    OUT_JSON.write_text(json.dumps(spine, indent=1))
    print("wrote", OUT_JSON)
    print("animations:", list(spine["animations"].keys()))
    print("bones:", [b["name"] for b in BONES])


if __name__ == "__main__":
    main()
