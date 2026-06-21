from __future__ import annotations

import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SPINE_JSON = ROOT / "assets" / "poolside_redo" / "spine" / "poolside_redo.spine.json"
RHYTHM_JSON = ROOT / "docs" / "poolside_redo" / "rhythm" / "rhythm_verified.json"


PHASES = [
    ("phase_1_idle", "phase_1_setup", 0.22, 1.20),
    ("phase_2_beat", "phase_2_steady", 1.00, None),
    ("phase_3_fast", "phase_3_fast", 0.78, None),
    ("phase_4_finale", "phase_4_peak", 0.60, None),
]


def load_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8"))


def phase_frequency(rhythm: dict, phase_key: str) -> float:
    phases = rhythm["phases"]
    if phase_key in phases:
        return float(phases[phase_key]["beat_hz"])
    raise KeyError(phase_key)


def cycle_times(duration: float) -> list[float]:
    return [round(duration * f, 4) for f in (0.0, 0.25, 0.5, 0.75, 1.0)]


def sin_at(index: int) -> float:
    return math.sin(math.tau * [0.0, 0.25, 0.5, 0.75, 1.0][index])


def cos_at(index: int) -> float:
    return math.cos(math.tau * [0.0, 0.25, 0.5, 0.75, 1.0][index])


def translate_keys(duration: float, amp_x: float, amp_y: float) -> list[dict]:
    keys = []
    for i, t in enumerate(cycle_times(duration)):
        s = sin_at(i)
        c = cos_at(i)
        godot_y = -amp_y * (1.0 - c) * 0.5
        keys.append({"time": t, "x": round(amp_x * s, 3), "y": round(-godot_y, 3)})
    return keys


def rotate_keys(duration: float, degrees: float, phase_shift: int = 0) -> list[dict]:
    keys = []
    values = [0.0, 1.0, 0.0, -1.0, 0.0]
    for i, t in enumerate(cycle_times(duration)):
        keys.append({"time": t, "value": round(degrees * values[(i + phase_shift) % len(values)], 3)})
    return keys


def scale_keys(duration: float, sx: float, sy: float) -> list[dict]:
    keys = []
    values = [0.0, 1.0, 0.0, -0.55, 0.0]
    for i, t in enumerate(cycle_times(duration)):
        v = values[i]
        keys.append({"time": t, "x": round(1.0 + sx * v, 4), "y": round(1.0 - sy * v, 4)})
    return keys


def deform_vertices(strength: float) -> list[float]:
    # Deltas are Spine Y-up; the Godot importer flips Y when applying them.
    return [
        -4.0 * strength, 7.0 * strength,
        4.0 * strength, 7.0 * strength,
        -3.0 * strength, -5.0 * strength,
        3.0 * strength, -5.0 * strength,
    ]


def deform_keys(duration: float, amount: float) -> list[dict]:
    strengths = [0.0, amount, 0.0, -amount * 0.55, 0.0]
    keys = []
    for strength, t in zip(strengths, cycle_times(duration)):
        keys.append({
            "time": t,
            "offset": 0,
            "vertices": [round(v, 3) for v in deform_vertices(strength)],
        })
    return keys


def animation_for(hz: float, intensity: float, forced_duration: float | None, include_deform: bool) -> dict:
    duration = forced_duration if forced_duration is not None else max(0.32, round(1.0 / hz, 4))
    anim = {
        "duration": duration,
        "loop": True,
        "metadata": {"hz": hz, "intensity": intensity, "deform": include_deform},
        "bones": {
            "dancer_root": {
                "translate": translate_keys(duration, 10.0 * intensity, 26.0 * intensity),
            },
            "dancer_torso": {
                "rotate": rotate_keys(duration, 3.5 * intensity),
                "scale": scale_keys(duration, 0.025 * intensity, 0.035 * intensity),
            },
            "dancer_head": {"rotate": rotate_keys(duration, -2.2 * intensity)},
            "dancer_hair": {"rotate": rotate_keys(duration, -3.0 * intensity)},
            "dancer_left_arm": {"rotate": rotate_keys(duration, -9.0 * intensity)},
            "dancer_right_arm": {"rotate": rotate_keys(duration, 9.0 * intensity)},
            "dancer_left_leg": {"rotate": rotate_keys(duration, 4.0 * intensity, 2)},
            "dancer_right_leg": {"rotate": rotate_keys(duration, -4.0 * intensity, 2)},
            "partner_root": {
                "translate": translate_keys(duration, 4.0 * intensity, 12.0 * intensity),
            },
            "partner_body": {"rotate": rotate_keys(duration, -2.0 * intensity)},
        },
    }
    if include_deform:
        anim["deform"] = {
            "default": {
                "dancer_torso_slot": {
                    "dancer_torso": deform_keys(duration, 1.0 * intensity),
                }
            }
        }
    return anim


def build() -> dict:
    data = load_json(SPINE_JSON)
    rhythm = load_json(RHYTHM_JSON)

    animations = {}
    for anim_name, rhythm_key, intensity, forced_duration in PHASES:
        hz = phase_frequency(rhythm, rhythm_key)
        animations[anim_name] = animation_for(hz, intensity, forced_duration, include_deform=True)
    hz = phase_frequency(rhythm, "phase_3_fast")
    animations["bones_only_comparison"] = animation_for(hz, 0.78, None, include_deform=False)

    data["animations"] = animations
    data.setdefault("metadata", {})["stage"] = 3
    data["metadata"]["rhythm_source"] = str(RHYTHM_JSON.relative_to(ROOT)).replace("\\", "/")
    data["metadata"]["animation_names"] = list(animations.keys())
    SPINE_JSON.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"updated {SPINE_JSON.relative_to(ROOT)} with {len(animations)} animations")
    return data


def main() -> None:
    build()


if __name__ == "__main__":
    main()
