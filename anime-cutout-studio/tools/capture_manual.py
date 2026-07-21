#!/usr/bin/env python
"""Capture reproducible full-window screenshots for docs/MANUAL.md.

Run from the repository root on Windows.  The script drives the real application
and bundled dryad.jpg through representative states, maximizes the Tk window,
then writes resized progressive JPEGs to docs/manual/.
"""
from __future__ import annotations

import ctypes
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageGrab
import win32gui

# Tk reports logical pixels when Windows display scaling is above 100%, while
# ImageGrab uses physical pixels.  Opt in before creating any window so the
# capture rectangle includes the real bottom/right edges instead of truncating
# the application at the scaled logical bounds.
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

from studio.app import App
from studio.backend import cv2
from studio.spinetree_drag import make_dnd_root


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "dryad.jpg"
OUT = ROOT / "docs" / "manual"
MAX_WIDTH = 1200


def settle(root, seconds: float = 0.35) -> None:
    root.update_idletasks()
    root.update()
    time.sleep(seconds)
    root.update_idletasks()
    root.update()


def capture(root, name: str, foreground=None) -> None:
    """Capture the maximized application and encode a compact documentation JPG."""
    root.lift()
    front = foreground or root
    front.lift()
    front.attributes("-topmost", True)
    settle(root, 0.25)
    front.attributes("-topmost", False)
    hwnd = win32gui.GetParent(root.winfo_id()) or root.winfo_id()
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    image = ImageGrab.grab(bbox=(left, top, right, bottom),
                           all_screens=False).convert("RGB")
    if image.width > MAX_WIDTH:
        height = round(image.height * MAX_WIDTH / image.width)
        image = image.resize((MAX_WIDTH, height), Image.Resampling.LANCZOS)
    path = OUT / f"{name}.jpg"
    image.save(path, "JPEG", quality=84, subsampling=1,
               optimize=True, progressive=True)
    print(f"{path.relative_to(ROOT)}  {image.width}x{image.height}  {path.stat().st_size} bytes")


def load_sample(app: App) -> None:
    """Equivalent to Open… without displaying a native file dialog."""
    app.st.load_image(str(SAMPLE))
    app.sel = None
    app.hole = None
    app.delete_point_mode = False
    app.listbox.delete(0, "end")
    app.name_var.set("")
    app.cut_panel.text_var.set("")
    app.cut_panel.name_var.set("")
    app.cut_panel.on_character_changed()
    app._rebuild_ws_bar()
    app.preview_bgr = app.st.image_bgr.copy()
    app.zoom = 1.0
    app.pan = [0, 0]
    app.mode.set("cut")
    app.on_mode_change()
    app.side_canvas.yview_moveto(0)
    app.set_status("Loaded dryad.jpg. Click 'Auto separate' or carve a character in Cut.")
    app.refresh()


def select_character(app: App, character) -> None:
    app._fill_list(app.st.characters)
    app.select_character(character)
    app.side_canvas.yview_moveto(0)
    app.refresh()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    # Fits the 1600x900 physical capture display with title bar and status intact.
    root = make_dnd_root("1540x820+10+0")
    app = App(root)
    settle(root)

    capture(root, "01-ui-overview")

    load_sample(app)
    settle(root)
    capture(root, "02-image-loaded")

    characters = app.st.auto_separate()
    app._after_separate(characters)
    settle(root)
    capture(root, "03-auto-separated")

    female = next((ch for ch in characters if ch.gender == "female"), characters[-1])
    male = next((ch for ch in characters if ch is not female), characters[0])
    female.name = "Dryad"
    select_character(app, female)
    app.name_var.set("Dryad")
    if male.face_box:
        x0, y0, x1, y1 = male.face_box
        female.neg_points.append(((x0 + x1) // 2, (y0 + y1) // 2))
        app.st.resegment(female)
    app.set_status("Dryad: negative point added; mask re-segmented.")
    app.refresh()
    settle(root)
    capture(root, "04-character-refine")

    # Alternative route: whole-image CLIPSeg creates top-level Characters.
    load_sample(app)
    app.cut_panel.text_var.set("woman")
    woman = app.st.cut_by_prompt("woman")
    woman.name = "woman"
    select_character(app, woman)
    app.side_canvas.yview_moveto(0.40)
    app.set_status('Created "woman" from the whole image. Left/right-click to refine it.')
    settle(root)
    capture(root, "05-clipseg-whole-woman")

    app.cut_panel.text_var.set("man")
    man = app.st.cut_by_prompt("man")
    man.name = "man"
    select_character(app, man)
    app.set_status('Created "man" from the whole image. Characters now contains two items.')
    settle(root)
    capture(root, "06-clipseg-whole-man")

    app.cut_panel.text_var.set("hair")
    app.cut_panel.name_var.set("hair")
    select_character(app, woman)
    hair = app.st.cut_part_by_prompt(woman, "hair", name="hair")
    app.cut_panel.sel_part = hair
    app.cut_panel.fill_tree()
    app.side_canvas.yview_moveto(0.38)
    app.set_status('Cut "hair" inside woman. The result is a Part, not a new Character.')
    app.refresh()
    settle(root)
    capture(root, "07-clipseg-part-hair")

    # Auto Set is shown on a clean tree to avoid a duplicate hair node.
    app.st.remove_part(hair)
    app.cut_panel.sel_part = None
    made = app.st.auto_parts(woman)
    app.cut_panel.fill_tree()
    app.side_canvas.yview_moveto(1.0)
    app.set_status(f"Auto set finished: {len(made)} part(s) created.")
    app.refresh()
    settle(root)
    capture(root, "08-auto-set-parts")

    app.side_canvas.yview_moveto(0)
    select_character(app, woman)
    app.isolate_selected()
    app.side_canvas.yview_moveto(0)
    settle(root)
    capture(root, "09-isolated-workspace")

    # Inpaint on Main, with a small mask crossing a foreground edge.
    app.switch_workspace(0)
    h, w = app.st.image_bgr.shape[:2]
    app.hole = np.zeros((h, w), dtype=bool)
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.circle(mask, (930, 690), 44, 1, -1)
    app.hole = mask.astype(bool)
    app.mode.set("inpaint")
    app.on_mode_change()
    app.set_status("Inpaint mask painted. Red marks the pixels LaMa will replace.")
    app.refresh()
    settle(root)
    capture(root, "10-inpaint-mask")

    before = app.st.image_bgr.copy()
    hole = app.hole.copy()
    result = app.st.inpaint(hole)
    app._after_inpaint(before, hole, result)
    settle(root)
    capture(root, "11-inpaint-result")

    # Return to a visible cutout and show the real pop-out preview over the app.
    app.mode.set("cut")
    app.on_mode_change()
    if app.st.characters:
        select_character(app, app.st.characters[-1])
    app.open_preview_window()
    settle(root)
    capture(root, "12-preview-export", foreground=app.pv_win)
    if app.pv_win is not None:
        app._close_preview_window()
    print("done")
    root.destroy()


if __name__ == "__main__":
    main()
