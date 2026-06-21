"""Build the missionary h-loop in the D:/claude Spine editor via MCP.

Pipeline (all headless):
  1. import each part as a slot, auto-mesh it
  2. position slots (tx,ty) to reconstruct the scene from placement.json
  3. puppet-warp pins + keyframes:
       - man_hips/man_leg: piston thrust (in/out, ~3.4 Hz from EVS ref)
       - girl_body: counter-sway
       - girl_head: mouth open/close + small bob
  4. export a frame sequence over one loop
Outputs frames to outputs/anim_frames/.
"""
from __future__ import annotations
import base64
import json
import math
from pathlib import Path

from mcp_drive import MCP

ROOT = Path(__file__).resolve().parents[1]
PARTS = ROOT / "outputs" / "parts"
OUTF = ROOT / "outputs" / "anim_frames"
OUTF.mkdir(parents=True, exist_ok=True)
PLACE = json.loads((PARTS / "placement.json").read_text())

# z-order back→front: man leg, man hips, girl body, girl head
ORDER = ["man_leg", "girl_body", "man_hips", "girl_head"]

LOOP = 0.6          # seconds (from EVS ~0.58s)
FPS = 24
THRUST = 26.0       # px the man drives in/out
SWAY = 10.0         # px girl body counter-move


def txt(r):
    try:
        return json.loads(r["content"][0]["text"])
    except Exception:
        return r


def data_url(p: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()


def main():
    m = MCP(); m.initialize()
    slots = {}
    for i, name in enumerate(ORDER):
        m.call("ai.import_image", {"dataUrl": data_url(PARTS / f"{name}.png"),
                                   "name": name})
        m.call("ai.mesh_auto_foreground", {"cols": 5, "rows": 5, "alphaThreshold": 10})
        m.call("ai.mesh_apply", {})
        slots[name] = i
        print(f"imported {name} -> slot {i}")

    # Position slots: editor origin is top-left of first import; set tx,ty as the
    # delta of each part's placement from a reference (girl_body).
    pj = txt(m.call("ai.export_project_json", {}))
    data = pj["result"]["data"]
    ref = PLACE["girl_body"]
    for s in data["slots"]:
        nm = s["name"]
        if nm in PLACE:
            s["tx"] = PLACE[nm]["x"] - ref["x"]
            s["ty"] = -(PLACE[nm]["y"] - ref["y"])   # editor y-up
    m.call("ai.load_project", {"json": json.dumps({"data": data})})
    print("positioned slots; verifying with a static frame")

    fr = txt(m.call("ai.export_animation_frame", {"time": 0, "format": "png"}))
    _save_frame(fr, OUTF / "compose_test.png")
    print("wrote compose_test.png")
    m.close()


def _save_frame(fr, path: Path):
    # frame result carries a data URL or base64 png
    res = fr.get("result", fr) if isinstance(fr, dict) else fr
    s = json.dumps(res)
    import re
    mobj = re.search(r"data:image/png;base64,([A-Za-z0-9+/=]+)", s)
    if not mobj:
        mobj = re.search(r'"(?:png|image|data)"\s*:\s*"([A-Za-z0-9+/=]{100,})"', s)
    if mobj:
        path.write_bytes(base64.b64decode(mobj.group(1)))
        return True
    path.with_suffix(".json").write_text(s[:2000])
    print("  (no image found; dumped json head)")
    return False


if __name__ == "__main__":
    main()
