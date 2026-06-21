"""Cut the source image into animation parts using anime-cutout-studio (SAM2).

Parts for a missionary h-loop on 0f5d81fd (1152x768, girl lying head-left,
man on the right):
  girl_body  - torso + legs (the base layer that sways)
  girl_head  - head/face (gets mouth + eye mesh-deform)
  man_hips   - man's pelvis/thigh at the join (the piston that thrusts)

Each part is saved as a tight RGBA PNG plus its (x,y) placement in the original,
so the editor can position layers to reconstruct the scene.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio.backend import Studio, cv2          # noqa: E402
import numpy as np                               # noqa: E402

SRC = "outputs/_src.jpg"
OUT = Path("outputs/parts")
OUT.mkdir(parents=True, exist_ok=True)

# box = (x0,y0,x1,y1) in original pixels; use_matte gates by anime foreground.
PARTS = [
    ("girl_head", (95, 70, 445, 410), True),
    ("girl_body", (330, 210, 840, 768), True),
    ("man_hips",  (740, 360, 1080, 700), False),
    ("man_leg",   (820, 340, 1152, 768), False),
]


def main():
    st = Studio(); st.load_image(SRC)
    placement = {}
    for name, box, matte in PARTS:
        ch = st.add_character_from_box(box, use_matte=matte)
        bgra = st.cutout_rgba(ch)
        a = bgra[:, :, 3]
        ys, xs = np.where(a > 8)
        if xs.size == 0:
            print(f"[skip] {name}: empty"); continue
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        layer = bgra[y0:y1, x0:x1]
        cv2.imwrite(str(OUT / f"{name}.png"), layer)
        placement[name] = {"x": int(x0), "y": int(y0),
                           "w": int(x1 - x0), "h": int(y1 - y0)}
        print(f"{name}: {layer.shape[1]}x{layer.shape[0]} at ({x0},{y0})")
        # clear so each part is segmented independently of the others
        st.remove_character(ch)
    (OUT / "placement.json").write_text(json.dumps(placement, indent=2))
    print("placement ->", OUT / "placement.json")


if __name__ == "__main__":
    main()
