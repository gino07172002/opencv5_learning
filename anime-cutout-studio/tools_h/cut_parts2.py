"""Cut animatable parts from the user's pre-cut girl.png / man.png (d:/sexgirl).

Focus = clear motion + obvious insertion, minimal seams:
  girl_torso  - girl above the hip (head/chest/belly); squashes/sways
  girl_thigh  - raised thigh; rotates about the hip as she's thrust into
  man_body    - the whole man layer; the PISTON — slides far along the insertion
                axis for an obvious in/out

Parts keep their ORIGINAL canvas position (full 1152x768, alpha-masked), so the
editor just stacks them; pivots are recorded for the hip rotation.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio.backend import cv2          # noqa: E402
import numpy as np                       # noqa: E402

SRC = Path(r"D:/sexgirl")
OUT = Path("outputs/parts2")
OUT.mkdir(parents=True, exist_ok=True)
W, H = 1152, 768

# part -> (source, keep-box, pivot or None).  None box = whole layer (no holes).
PARTS = {
    "girl_full":  ("girl", None, None),                          # complete girl, no holes
    "girl_thigh": ("girl", (470, 300, 800, 560), (500, 440)),    # overlay, swings at hip
    "man_body":   ("man",  None, None),                          # complete man = the piston
}
# insertion axis (man slides toward girl's hip): unit vector, image space y-down
INSERT_AXIS = (-0.82, 0.16)


def load(name):
    img = cv2.imread(str(SRC / f"{name}.png"), cv2.IMREAD_UNCHANGED)
    if img is None or img.shape[2] != 4:
        raise SystemExit(f"need RGBA: {SRC / (name + '.png')}")
    return img


def main():
    layers = {"girl": load("girl"), "man": load("man")}
    meta = {"insert_axis": list(INSERT_AXIS), "parts": {}}
    for name, (src, box, pivot) in PARTS.items():
        out = layers[src].copy()
        if box is not None:
            x0, y0, x1, y1 = box
            keep = np.zeros((H, W), np.uint8); keep[y0:y1, x0:x1] = 1
            out[:, :, 3] = (out[:, :, 3] * keep).astype(np.uint8)
        a = out[:, :, 3]
        if (a > 8).sum() < 200:
            print(f"[skip] {name}: empty"); continue
        cv2.imwrite(str(OUT / f"{name}.png"), out)
        ys, xs = np.where(a > 8)
        meta["parts"][name] = {
            "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
            "pivot": list(pivot) if pivot else None,
        }
        print(f"{name}: {int((a>8).sum())}px pivot={pivot}")
    (OUT / "parts.json").write_text(json.dumps(meta, indent=2))
    print("meta ->", OUT / "parts.json")


if __name__ == "__main__":
    main()
