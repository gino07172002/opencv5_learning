import copy
import json
import math
import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "assets" / "poolside"
SOURCE_JSON = SOURCE_DIR / "spine" / "poolside.spine.json"
SOURCE_RHYTHM = ROOT / "docs" / "rhythm" / "rhythm_evs0032.json"
OUT_DIR = ROOT / "assets" / "poolside_codex"
OUT_SPINE_DIR = OUT_DIR / "spine"
OUT_PARTS_DIR = OUT_SPINE_DIR / "parts"
OUT_JSON = OUT_SPINE_DIR / "poolside_codex.spine.json"

MESH_SLOTS = {"girl_torso", "girl_hips"}
BASE_STROKE_PX = 70.0
CANVAS_W = 1024
CANVAS_H = 1536
CANVAS_CENTER = (CANVAS_W * 0.5, CANVAS_H * 0.5)


SLOT_TO_BONE = {
    "girl_hips": "hip",
    "male_body": "male_piston",
    "girl_torso": "torso",
    "girl_left_leg": "left_leg",
    "girl_right_leg": "right_leg",
    "girl_arms_up": "arms_up",
    "girl_head": "head",
    "girl_hair": "hair",
}


def copy_assets() -> None:
    OUT_PARTS_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SOURCE_DIR / "background.png", OUT_DIR / "background.png")
    for src in (SOURCE_DIR / "spine" / "parts").glob("*.png"):
        shutil.copy2(src, OUT_PARTS_DIR / src.name)


def alpha_bbox(slot: str) -> tuple[int, int, int, int]:
    path = SOURCE_DIR / "spine" / "parts" / f"{slot}.png"
    alpha = Image.open(path).convert("RGBA").getchannel("A")
    bbox = alpha.getbbox()
    if bbox is None:
        return (0, 0, CANVAS_W, CANVAS_H)
    return bbox


def pivot_from_bbox(slot: str, bbox: tuple[int, int, int, int]) -> tuple[float, float]:
    x0, y0, x1, y1 = bbox
    cx = (x0 + x1) * 0.5
    cy = (y0 + y1) * 0.5
    if slot == "girl_torso":
        return (cx, y1 - (y1 - y0) * 0.22)
    if slot == "girl_hips":
        return (cx, y0 + (y1 - y0) * 0.42)
    if slot in {"girl_left_leg", "girl_right_leg"}:
        return (cx, y0 + (y1 - y0) * 0.18)
    if slot == "girl_arms_up":
        return (cx, y0 + (y1 - y0) * 0.35)
    if slot == "male_body":
        return (cx, y0 + (y1 - y0) * 0.55)
    return (cx, cy)


def region_attachment_for_bone(bone_pos: tuple[float, float]) -> dict:
    bx, by = bone_pos
    return {
        "x": round(CANVAS_CENTER[0] - bx, 4),
        "y": round(by - CANVAS_CENTER[1], 4),
        "rotation": 0,
        "width": CANVAS_W,
        "height": CANVAS_H,
    }


def grid_mesh_for_bone(bone_pos: tuple[float, float], cols: int = 6, rows: int = 8) -> dict:
    bx, by = bone_pos

    vertices = []
    uvs = []
    for row in range(rows + 1):
        v = row / rows
        canvas_y = CANVAS_H * v
        for col in range(cols + 1):
            u = col / cols
            canvas_x = CANVAS_W * u
            vertices.extend([round(canvas_x - bx, 4), round(by - canvas_y, 4)])
            uvs.extend([round(u, 6), round(v, 6)])

    triangles = []
    stride = cols + 1
    for row in range(rows):
        for col in range(cols):
            a = row * stride + col
            b = a + 1
            c = a + stride
            d = c + 1
            triangles.extend([a, b, c, b, d, c])

    return {
        "type": "mesh",
        "uvs": uvs,
        "triangles": triangles,
        "vertices": vertices,
        "hull": (cols + 1) * (rows + 1),
        "width": CANVAS_W,
        "height": CANVAS_H,
    }


def piston_keys(hz: float, stroke_px: float, duration: float, hold_at_end: bool = False) -> list[dict]:
    if hz <= 0.0 or stroke_px <= 0.0:
        return [
            {"time": 0.0, "x": 0.0, "y": 0.0},
            {"time": round(duration * 0.5, 4), "x": 0.0, "y": 0.0},
            {"time": duration, "x": 0.0, "y": 0.0},
        ]

    period = 1.0 / hz
    step = period / 4.0
    active_duration = duration
    if hold_at_end:
        active_duration = max(period, duration - period * 0.5)

    keys = []
    count = int(math.floor(active_duration / step))
    for i in range(count + 1):
        t = min(i * step, active_duration)
        x = stroke_px * math.sin(math.tau * hz * t)
        keys.append({"time": round(t, 4), "x": round(x, 4), "y": 0.0, "curve": "linear"})
    if keys[-1]["time"] < active_duration:
        x = stroke_px * math.sin(math.tau * hz * active_duration)
        keys.append({"time": round(active_duration, 4), "x": round(x, 4), "y": 0.0, "curve": "linear"})
    if hold_at_end:
        keys.append({"time": round(duration, 4), "x": round(stroke_px * 0.65, 4), "y": 0.0, "curve": "linear"})
    return keys


def wave_rotate_keys(hz: float, amplitude_deg: float, duration: float, phase: float = 0.0) -> list[dict]:
    if hz <= 0.0 or amplitude_deg == 0.0:
        return [{"time": 0.0, "value": 0.0}, {"time": duration, "value": 0.0}]
    period = 1.0 / hz
    step = period / 4.0
    keys = []
    for i in range(int(math.floor(duration / step)) + 1):
        t = min(i * step, duration)
        value = amplitude_deg * math.sin(math.tau * hz * t + phase)
        keys.append({"time": round(t, 4), "value": round(value, 4), "curve": "linear"})
    if keys[-1]["time"] < duration:
        keys.append({"time": duration, "value": 0.0, "curve": "linear"})
    return keys


def scale_keys(hz: float, sx_amp: float, sy_amp: float, duration: float) -> list[dict]:
    if hz <= 0.0:
        return [{"time": 0.0, "x": 1.0, "y": 1.0}, {"time": duration, "x": 1.0, "y": 1.0}]
    period = 1.0 / hz
    step = period / 4.0
    keys = []
    for i in range(int(math.floor(duration / step)) + 1):
        t = min(i * step, duration)
        impulse = max(0.0, math.sin(math.tau * hz * t))
        keys.append({
            "time": round(t, 4),
            "x": round(1.0 + sx_amp * impulse, 4),
            "y": round(1.0 - sy_amp * impulse, 4),
            "curve": "linear",
        })
    if keys[-1]["time"] < duration:
        keys.append({"time": duration, "x": 1.0, "y": 1.0, "curve": "linear"})
    return keys


def deform_offsets(att: dict, strength: float, slot: str) -> list[float]:
    verts = att["vertices"]
    xs = verts[0::2]
    ys = verts[1::2]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    cx = (min_x + max_x) * 0.5
    cy = (min_y + max_y) * 0.5
    half_w = max((max_x - min_x) * 0.5, 1.0)
    half_h = max((max_y - min_y) * 0.5, 1.0)

    flat = []
    for x, y in zip(xs, ys):
        nx = (x - cx) / half_w
        ny = (y - cy) / half_h
        focus = math.exp(-((nx * 1.25) ** 2 + (ny * 1.8) ** 2))
        side_pull = -nx * strength * 7.0 * focus
        vertical = (1.0 - abs(ny)) * strength * 5.0 * focus
        if slot == "girl_hips":
            vertical *= -0.6
            side_pull *= 1.2
        flat.extend([round(side_pull, 4), round(vertical, 4)])
    return flat


def deform_keys(att: dict, hz: float, duration: float, strength: float, slot: str) -> list[dict]:
    if hz <= 0.0:
        return [{"time": 0.0, "offset": 0, "vertices": [0.0] * len(att["vertices"])}]
    period = 1.0 / hz
    keys = []
    for i in range(int(math.floor(duration / (period / 2.0))) + 1):
        t = min(i * period / 2.0, duration)
        impulse = max(0.0, math.sin(math.tau * hz * t))
        verts = deform_offsets(att, strength * impulse, slot)
        keys.append({"time": round(t, 4), "offset": 0, "vertices": verts, "curve": "linear"})
    if keys[-1]["time"] < duration:
        keys.append({"time": duration, "offset": 0, "vertices": [0.0] * len(att["vertices"]), "curve": "linear"})
    if not any(any(abs(v) > 0.01 for v in key["vertices"]) for key in keys):
        peak = min(period * 0.25, duration)
        keys.insert(1, {"time": round(peak, 4), "offset": 0, "vertices": deform_offsets(att, strength, slot), "curve": "linear"})
    return keys


def build_phase(name: str, hz: float, amp_ratio: float, duration: float, mesh_atts: dict, hold: bool = False) -> dict:
    stroke = round(BASE_STROKE_PX * amp_ratio, 4)
    bones = {
        "male_piston": {"translate": piston_keys(hz, stroke, duration, hold)},
        "hip": {
            "rotate": wave_rotate_keys(hz, 1.7 * amp_ratio, duration, math.pi * 0.25),
            "scale": scale_keys(hz, 0.012 * amp_ratio, 0.018 * amp_ratio, duration),
        },
        "torso": {
            "rotate": wave_rotate_keys(hz, -2.2 * amp_ratio, duration, math.pi * 0.55),
            "scale": scale_keys(hz, 0.02 * amp_ratio, 0.026 * amp_ratio, duration),
        },
        "head": {"rotate": wave_rotate_keys(hz, 1.3 * amp_ratio, duration, math.pi * 1.1)},
        "hair": {"rotate": wave_rotate_keys(hz, 2.8 * amp_ratio, duration, math.pi * 1.45)},
        "arms_up": {"rotate": wave_rotate_keys(hz, 1.0 * amp_ratio, duration, math.pi * 0.85)},
        "left_leg": {"rotate": wave_rotate_keys(hz, 1.4 * amp_ratio, duration, math.pi * 0.15)},
        "right_leg": {"rotate": wave_rotate_keys(hz, -1.2 * amp_ratio, duration, math.pi * 0.35)},
    }

    anim = {
        "bones": bones,
        "duration": duration,
        "loop": not hold,
        "codex_stage3": {
            "piston_hz": hz,
            "stroke_px": stroke,
            "source": "docs/rhythm/rhythm_evs0032.json",
        },
    }
    if hz > 0.0:
        anim["deform"] = {"default": {}}
        for slot, att in mesh_atts.items():
            anim["deform"]["default"][slot] = {
                slot: deform_keys(att, hz, duration, 1.0 + amp_ratio, slot)
            }
    return anim


def build() -> dict:
    data = json.loads(SOURCE_JSON.read_text(encoding="utf-8"))
    rhythm = json.loads(SOURCE_RHYTHM.read_text(encoding="utf-8"))
    result = copy.deepcopy(data)
    result["skeleton"]["hash"] = "poolside_codex_stage3"
    result["skeleton"]["images"] = "./parts/"
    result["skeleton"]["width"] = CANVAS_W
    result["skeleton"]["height"] = CANVAS_H

    slot_order = [slot["name"] for slot in data["slots"]]
    pivots = {}
    for slot in slot_order:
        pivots[SLOT_TO_BONE[slot]] = pivot_from_bbox(slot, alpha_bbox(slot))

    result["bones"] = [{"name": "__codex_canvas_root", "x": 0, "y": 0, "length": 1}]
    for bone_name in ["hip", "torso", "head", "hair", "arms_up", "left_leg", "right_leg", "male_piston"]:
        bx, by = pivots[bone_name]
        result["bones"].append({
            "name": bone_name,
            "parent": "__codex_canvas_root",
            "x": round(bx, 4),
            "y": round(-by, 4),
            "rotation": 0,
            "length": 180 if bone_name != "male_piston" else 228,
        })

    result["slots"] = [
        {"name": slot, "bone": SLOT_TO_BONE[slot], "attachment": slot}
        for slot in slot_order
    ]

    skin = result["skins"][0]
    mesh_atts = {}
    skin["attachments"] = {}
    for slot in slot_order:
        bone_name = SLOT_TO_BONE[slot]
        bone_pos = pivots[bone_name]
        if slot in MESH_SLOTS:
            att = grid_mesh_for_bone(bone_pos)
            mesh_atts[slot] = att
        else:
            att = region_attachment_for_bone(bone_pos)
        skin["attachments"][slot] = {slot: att}

    phases = rhythm["phases"]
    result["animations"] = {
        "1_insert": build_phase("1_insert", 0.0, 0.0, 1.0, mesh_atts),
        "2_thrust": build_phase(
            "2_thrust",
            float(phases["2_thrust"]["piston_hz"]),
            float(phases["2_thrust"]["stroke_amp"]),
            1.6,
            mesh_atts,
        ),
        "3_speedup": build_phase(
            "3_speedup",
            float(phases["3_speedup"]["piston_hz"]),
            float(phases["3_speedup"]["stroke_amp"]),
            1.4118,
            mesh_atts,
        ),
        "4_climax": build_phase(
            "4_climax",
            float(phases["4_climax"]["piston_hz"]),
            float(phases["4_climax"]["stroke_amp"]),
            1.5,
            mesh_atts,
            hold=True,
        ),
        "stage3_bones_only": build_phase("stage3_bones_only", 2.5, 1.0, 1.6, mesh_atts),
    }
    result["animations"]["stage3_bones_only"].pop("deform", None)
    result["animations"]["stage3_bones_only"]["codex_stage3"]["comparison"] = "bones_only"
    return result


def main() -> None:
    copy_assets()
    data = build()
    OUT_SPINE_DIR.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"wrote {OUT_JSON.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
