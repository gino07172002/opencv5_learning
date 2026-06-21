from copy import deepcopy

from character_parts import normalize_spec_for_orientation


spec = {
    "source_size": [100, 200],
    "parts": [
        {
            "id": "arm",
            "pivot": [20, 30],
            "polygons": [[[10, 20], [30, 20], [20, 40]]],
            "extensions": [{"center": [25, 35], "radius": 4}],
            "local_position": [12, 3],
        }
    ],
}

left = normalize_spec_for_orientation(deepcopy(spec), "screen_left")
assert left == spec

right = normalize_spec_for_orientation(deepcopy(spec), "screen_right")
part = right["parts"][0]
assert part["pivot"] == [80, 30]
assert part["polygons"] == [[[90, 20], [70, 20], [80, 40]]]
assert part["extensions"][0]["center"] == [75, 35]
assert part["local_position"] == [-12, 3]

print("PASS character parts orientation normalization")
