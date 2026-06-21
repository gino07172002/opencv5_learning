from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ASSET_DIR = ROOT / "assets" / "poolside_redo"
STAGE1 = ASSET_DIR / "stage1_manifest.json"
SPINE_DIR = ASSET_DIR / "spine"
SPINE_JSON = SPINE_DIR / "poolside_redo.spine.json"


BONE_PARENTS = {
    "root": "",
    "partner_root": "root",
    "partner_body": "partner_root",
    "dancer_root": "root",
    "dancer_hips": "dancer_root",
    "dancer_torso": "dancer_root",
    "dancer_head": "dancer_torso",
    "dancer_hair": "dancer_head",
    "dancer_left_arm": "dancer_torso",
    "dancer_right_arm": "dancer_torso",
    "dancer_left_leg": "dancer_root",
    "dancer_right_leg": "dancer_root",
}


BONE_LENGTHS = {
    "partner_root": 260,
    "partner_body": 520,
    "dancer_root": 120,
    "dancer_hips": 120,
    "dancer_torso": 230,
    "dancer_head": 90,
    "dancer_hair": 95,
    "dancer_left_arm": 220,
    "dancer_right_arm": 220,
    "dancer_left_leg": 350,
    "dancer_right_leg": 350,
}


SLOT_BONES = {
    "partner_body": "partner_body",
    "dancer_left_leg": "dancer_left_leg",
    "dancer_right_leg": "dancer_right_leg",
    "dancer_hips": "dancer_hips",
    "dancer_torso": "dancer_torso",
    "dancer_left_arm": "dancer_left_arm",
    "dancer_right_arm": "dancer_right_arm",
    "dancer_head": "dancer_head",
    "dancer_hair": "dancer_hair",
}

DRAW_ORDER = [
    "partner_body",
    "dancer_hair",
    "dancer_left_leg",
    "dancer_right_leg",
    "dancer_hips",
    "dancer_torso",
    "dancer_left_arm",
    "dancer_right_arm",
    "dancer_head",
]


def load_stage1() -> dict:
    if not STAGE1.exists():
        raise FileNotFoundError(f"Run Stage 1 first: {STAGE1}")
    return json.loads(STAGE1.read_text(encoding="utf-8"))


def local_transform(global_pos: tuple[float, float], parent_pos: tuple[float, float]) -> dict:
    dx = global_pos[0] - parent_pos[0]
    dy = global_pos[1] - parent_pos[1]
    return {"x": round(dx, 3), "y": round(-dy, 3)}


def region_attachment(name: str, record: dict) -> dict:
    ox, oy = record["offset_from_pivot"]
    return {
        "type": "region",
        "path": f"res://{record['path']}",
        "x": ox,
        "y": -oy,
        "width": record["size"][0],
        "height": record["size"][1],
    }


def torso_mesh_attachment(record: dict) -> dict:
    ox, oy = record["offset_from_pivot"]
    width, height = record["size"]
    corners = [
        (ox - width * 0.5, oy - height * 0.5),
        (ox + width * 0.5, oy - height * 0.5),
        (ox + width * 0.5, oy + height * 0.5),
        (ox - width * 0.5, oy + height * 0.5),
    ]
    vertices: list[float] = []
    for x, y in corners:
        vertices.extend([round(x, 3), round(-y, 3)])
    return {
        "type": "mesh",
        "path": f"res://{record['path']}",
        "uvs": [0, 0, 1, 0, 1, 1, 0, 1],
        "triangles": [0, 1, 2, 2, 3, 0],
        "vertices": vertices,
        "hull": 4,
        "width": width,
        "height": height,
    }


def build() -> dict:
    stage1 = load_stage1()
    SPINE_DIR.mkdir(parents=True, exist_ok=True)
    parts = stage1["parts"]

    globals_by_bone: dict[str, tuple[float, float]] = {"root": (0.0, 0.0)}
    globals_by_bone["partner_root"] = tuple(parts["partner_body"]["pivot"])
    globals_by_bone["partner_body"] = tuple(parts["partner_body"]["pivot"])
    globals_by_bone["dancer_root"] = tuple(parts["dancer_hips"]["pivot"])
    for name in (
        "dancer_hips",
        "dancer_torso",
        "dancer_head",
        "dancer_hair",
        "dancer_left_arm",
        "dancer_right_arm",
        "dancer_left_leg",
        "dancer_right_leg",
    ):
        globals_by_bone[name] = tuple(parts[name]["pivot"])

    bones = []
    for name, parent in BONE_PARENTS.items():
        spec = {"name": name}
        if parent:
            spec["parent"] = parent
        parent_pos = globals_by_bone.get(parent, (0.0, 0.0))
        spec.update(local_transform(globals_by_bone.get(name, (0.0, 0.0)), parent_pos))
        if name in BONE_LENGTHS:
            spec["length"] = BONE_LENGTHS[name]
        bones.append(spec)

    slots = []
    attachments = {}
    for name in DRAW_ORDER:
        if name not in SLOT_BONES:
            continue
        slot_name = f"{name}_slot"
        slots.append({"name": slot_name, "bone": SLOT_BONES[name], "attachment": name})
        attachment = torso_mesh_attachment(parts[name]) if name == "dancer_torso" else region_attachment(name, parts[name])
        attachments[slot_name] = {name: attachment}

    data = {
        "skeleton": {"spine": "4.1.00", "images": "res://assets/poolside_redo/parts/"},
        "metadata": {
            "stage": 2,
            "asset_mode": stage1["asset_mode"],
            "canvas": stage1["canvas"],
            "safe_non_explicit": True,
        },
        "bones": bones,
        "slots": slots,
        "skins": [{"name": "default", "attachments": attachments}],
        "animations": {},
    }
    SPINE_JSON.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"wrote {SPINE_JSON.relative_to(ROOT)}")
    return data


def main() -> None:
    build()


if __name__ == "__main__":
    main()
