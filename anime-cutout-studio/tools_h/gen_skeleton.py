"""Generate a REAL skeletal-animation Spine JSON: a jointed bone hierarchy for
the girl (torso chain + raised-leg chain + head) with a WEIGHTED mesh bound to
those bones, plus the man as the thrusting unit. 4 phased animations driven by
BONE ROTATIONS (so limbs actually articulate, no rigid patches, no seams).

Consumed by the extended importer (weightedmesh + runtime skinning).
"""
from __future__ import annotations
import json
import math
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

from spine_mesh import W, H, CX, CY, grid_mesh, n_verts

ROOT = Path(__file__).resolve().parents[1]
P2 = ROOT / "outputs" / "parts2"
GODOT = Path(r"D:/opencvTest/godot-character-demo/assets/spine")
OUT = GODOT / "hskeleton.spine.json"
COLS, ROWS = 18, 14
NV = n_verts(COLS, ROWS)

# joints in IMAGE px (x right, y DOWN), read off the gridded girl
J = {
    "hip":   (610, 470),
    "waist": (480, 400),
    "chest": (360, 305),
    "neck":  (305, 240),
    "head":  (240, 150),
    "knee":  (800, 360),
    "ankle": (815, 205),
}
# bone = (name, parent, headJoint, tailJoint). head is the pivot.
BONES_DEF = [
    ("hip",   "root",  "hip",   "waist"),
    ("waist", "hip",   "waist", "chest"),
    ("chest", "waist", "chest", "neck"),
    ("neck",  "chest", "neck",  "head"),
    ("head",  "neck",  "head",  None),
    ("thigh", "hip",   "hip",   "knee"),
    ("calf",  "thigh", "knee",  "ankle"),
]
# mouth/eyes for facial deform on top of skinning
MOUTH = (250, 245); EYE_L = (245, 152); EYE_R = (300, 150)


def yup(y):
    return H - y


def img_local(px, py):
    """image px -> skeleton-local Y-up px (skeleton origin = canvas center)."""
    return px - CX, CY - py


def alpha_center(png):
    a = np.array(Image.open(png).convert("RGBA"))[:, :, 3]
    ys, xs = np.where(a > 8)
    return float(xs.mean()), float(ys.mean())


# ---- bones: Spine x/y are LOCAL to parent. Build world then localize. -------
def build_bones():
    world = {"root": (0.0, 0.0)}    # name -> (wx, wy) skeleton-local Y-up
    for name, parent, head, tail in BONES_DEF:
        world[name] = img_local(*J[head])
    bones = [{"name": "root", "x": 0, "y": 0}]
    for name, parent, head, tail in BONES_DEF:
        wx, wy = world[name]
        pwx, pwy = world[parent] if parent in world else (0.0, 0.0)
        lx, ly = wx - pwx, wy - pwy
        b = {"name": name, "parent": parent, "x": round(lx, 1), "y": round(ly, 1)}
        # bone length = distance head->tail (Spine uses it for length/drawing)
        if tail:
            tx, ty = img_local(*J[tail])
            b["length"] = round(math.hypot(tx - wx, ty - wy), 1)
        bones.append(b)
    # man rig
    world["man_root"] = (0.0, 0.0)
    world["man_body"] = (0.0, 0.0)
    bones += [
        {"name": "man_root", "parent": "root", "x": 0, "y": 0},
        {"name": "man_body", "parent": "man_root", "x": 0, "y": 0},
    ]
    return bones, world


# ---- weighted mesh: bind each vertex to nearest 1-2 bones by distance --------
def bone_segments(world):
    """name -> (head_xy, tail_xy) skeleton-local, for distance weighting."""
    segs = {}
    for name, parent, head, tail in BONES_DEF:
        h = img_local(*J[head])
        t = img_local(*J[tail]) if tail else h
        segs[name] = (np.array(h), np.array(t))
    return segs


def dist_to_seg(p, a, b):
    ap = p - a; ab = b - a
    L2 = float(ab @ ab) or 1.0
    tt = max(0.0, min(1.0, float(ap @ ab) / L2))
    proj = a + tt * ab
    return float(np.hypot(*(p - proj)))


def weighted_vertices_flat(world, bones):
    """STANDARD Spine weighted-mesh `vertices`: a flat array where each vertex is
       [boneCount, boneIdx, bx, by, weight, boneIdx, bx, by, weight, ...]
    boneIdx = index into the `bones` array; (bx,by) = the vertex position in that
    bone's SETUP (bind) space. Our bones have no rotation, so bind space is just
    (vertex_skel_local - bone_skel_local), in Spine Y-up.
    Returns (flat_vertices, uvs, triangles)."""
    segs = bone_segments(world)
    names = list(segs.keys())
    bone_index = {b["name"]: i for i, b in enumerate(bones)}   # name -> Spine idx
    verts, uvs, tris, _ = grid_mesh(COLS, ROWS)
    flat = []
    for i in range(NV):
        vx, vy = verts[2 * i], verts[2 * i + 1]      # skeleton-local Y-up
        p = np.array([vx, vy])
        ds = sorted(((dist_to_seg(p, *segs[n]), n) for n in names))
        top = ds[:2]
        ws = [(1.0 / (d + 25.0), n) for d, n in top]
        s = sum(w for w, _ in ws) or 1.0
        infl = []
        for w, n in ws:
            bx, by = world[n]                         # bone world (skel-local)
            # bind-space coord: vertex relative to bone (no bone rotation)
            infl.append((bone_index[n], round(vx - bx, 2), round(vy - by, 2),
                         round(w / s, 4)))
        flat.append(len(infl))
        for bi, bxr, byr, wr in infl:
            flat += [bi, bxr, byr, wr]
    return flat, uvs, tris


# ---- animations: bone rotations (articulated limbs) -------------------------
def rot_keys(cycles, dur, amp, phase=0.0, bias=0.0):
    keys = []
    steps = max(12, int(cycles * 10))
    for i in range(steps + 1):
        t = dur * i / steps
        a = bias + amp * math.sin(2 * math.pi * cycles * (i / steps) + phase)
        keys.append({"time": round(t, 4), "angle": round(a, 2)})
    return keys


def man_translate(cycles, dur, depth, tremor=0.0, hold=False):
    AX, AY = -0.82, 0.16
    keys = []
    steps = max(12, int(cycles * 10))
    for i in range(steps + 1):
        t = dur * i / steps
        d = (math.sin(2 * math.pi * cycles * (i / steps)) * 0.5 + 0.5) * depth
        if tremor:
            d += tremor * math.sin(2 * math.pi * cycles * 6 * (i / steps))
        keys.append({"time": round(t, 4),
                     "x": round(AX * d, 2), "y": round(-AY * d, 2)})
    if hold:
        keys.append({"time": round(dur + 0.3, 4),
                     "x": round(AX * depth, 2), "y": round(-AY * depth, 2)})
    return keys


def face_deform(cycles, dur, verts, mouth_base=0.5, mouth_var=0.5, deep=0.0):
    """Mouth opens with each thrust, but its SIZE varies — a slow envelope makes
    some opens small and others a big DEEP moan-open. `deep` adds occasional
    extra-wide gasps. Blink mid-loop.
      mouth size = mouth_base + mouth_var*open*envelope, clamped, then a deep
      gasp boost on the envelope peak.
    """
    def local(px, py):
        return img_local(px, py)
    keys = []
    steps = max(24, int(cycles * 10))
    mlx, mly = local(*MOUTH)
    MAX_OPEN = 58.0
    for s in range(steps + 1):
        t = dur * s / steps; ph = s / steps
        thrust = math.sin(2 * math.pi * cycles * ph)          # per-thrust open
        open01 = 0.5 + 0.5 * thrust                            # 0..1 with thrust
        # slow envelope (1.5 waves over the loop) modulates how wide she opens
        env = 0.55 + 0.45 * math.sin(2 * math.pi * 1.5 * ph - 0.5)
        # deep-moan gasps: when the envelope peaks, open extra wide & hold
        gasp = deep * max(0.0, math.sin(2 * math.pi * 1.5 * ph - 0.5)) ** 3
        mouth = mouth_base * 0.3 + (mouth_var * open01 * env) + gasp
        mouth = max(0.0, min(1.0, mouth))
        blink = 1.0 if (0.62 < ph < 0.68) else 0.0
        flat = []
        for i in range(NV):
            vx, vy = verts[2 * i], verts[2 * i + 1]
            dx = dy = 0.0
            dm = math.hypot(vx - mlx, vy - mly)
            if dm < 60 and vy <= mly:
                dy -= MAX_OPEN * mouth * (1 - dm / 60)
            for (ex, ey) in (EYE_L, EYE_R):
                elx, ely = local(ex, ey)
                de = math.hypot(vx - elx, vy - ely)
                if de < 28:
                    dy += (ely - vy) * blink * (1 - de / 28)
            flat += [round(dx, 2), round(dy, 2)]
        keys.append({"time": round(t, 4), "offset": 0, "vertices": flat,
                     "curve": "linear"})
    return keys


def anim(cycles, dur, depth, sway, tremor=0.0, hold=False,
         mouth_var=0.5, deep=0.0):
    """sway = limb/torso shake amplitude multiplier. The 4 phases differ MOSTLY
    in sway (how hard everything shakes), only modestly in cadence — thrust vs
    speedup is a bigger, harder shake, not just faster."""
    verts, _, _, _ = grid_mesh(COLS, ROWS)
    return {
        "bones": {
            "man_root": {"translate": man_translate(cycles, dur, depth, tremor, hold)},
            # the raised leg recoils harder as sway grows
            "thigh": {"rotate": rot_keys(cycles, dur, 7 * sway)},
            "calf":  {"rotate": rot_keys(cycles, dur, 11 * sway, phase=0.6)},
            # torso rocks; head tips back on the in-stroke — all scaled by sway
            "waist": {"rotate": rot_keys(cycles, dur, 4 * sway, phase=0.3)},
            "chest": {"rotate": rot_keys(cycles, dur, 3.5 * sway, phase=0.5)},
            "head":  {"rotate": rot_keys(cycles, dur, 5 * sway, phase=0.8)},
        },
        "deform": {"default": {"girl": {"girl": face_deform(
            cycles, dur, verts, mouth_var=mouth_var, deep=deep)}}},
    }


def main():
    GODOT.mkdir(parents=True, exist_ok=True)
    # girl uses the full girl layer; copy it as 'girl.png'
    shutil.copyfile(P2 / "girl_full.png", GODOT / "girl.png")
    shutil.copyfile(P2 / "man_body.png", GODOT / "man_body.png")

    bones, world = build_bones()
    flat_verts, uvs, tris = weighted_vertices_flat(world, bones)

    # STANDARD Spine mesh attachment: type "mesh"; weighted is detected by
    # vertices.length != uvs.length (flat [N,boneIdx,bx,by,w,...]).
    girl_att = {
        "type": "mesh", "path": "girl.png",
        "uvs": uvs, "triangles": tris, "vertices": flat_verts,
        "hull": (COLS + 1) * 2 + (ROWS - 1) * 2,
        "width": W, "height": H,
    }
    spine = {
        "skeleton": {"width": W, "height": H, "images": "./", "spine": "4.2"},
        "bones": bones,
        "slots": [
            {"name": "man_body", "bone": "man_body", "attachment": "man_body"},
            {"name": "girl", "bone": "root", "attachment": "girl"},
        ],
        "skins": [{"name": "default", "attachments": {
            "man_body": {"man_body": {"path": "man_body.png", "x": 0, "y": 0,
                                      "width": W, "height": H}},
            "girl": {"girl": girl_att},
        }}],
        "animations": {
            # cadence rises only modestly (5->6->7); the real difference is SWAY
            # amplitude — thrust→speedup shakes much harder, not much faster.
            # mouth_var/deep grow too: speedup & climax have big deep moan-opens.
            "1_insert":  anim(1, 1.6, depth=115, sway=0.6, hold=True,
                              mouth_var=0.5, deep=0.2),
            "2_thrust":  anim(5, 2.0, depth=105, sway=1.1,
                              mouth_var=0.65, deep=0.4),
            "3_speedup": anim(6, 1.9, depth=100, sway=2.6,
                              mouth_var=0.9, deep=0.7),
            "4_climax":  anim(7, 1.8, depth=98, sway=3.8, tremor=10, hold=True,
                              mouth_var=1.0, deep=1.0),
        },
    }
    OUT.write_text(json.dumps(spine))
    print("wrote", OUT)
    print("bones:", [b["name"] for b in bones])
    print("weighted verts:", len(flat_verts)//5, " mesh", COLS, "x", ROWS)


if __name__ == "__main__":
    main()
