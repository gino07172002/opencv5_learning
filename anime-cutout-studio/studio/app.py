"""Interactive cutout studio (tkinter) — separate characters, cut their parts
into a layered tree (PSD/Spine), and inpaint regions hidden by occlusion.

Two modes:

* **Cut** — pick a character (Auto separate, or carve one by text). Then use the
  side **Cut / Split** panel to carve its part *tree* by text, box, or the
  default-part batch, at arbitrary depth. Left-click = "this IS the selected
  character/part" (positive), right-click = "is NOT" (negative); the mask
  re-runs on the fly. Save a layered **PSD** of the whole tree for Spine.
* **Inpaint** — paint over an area a character is missing (occluded) and fill it
  with LaMa.

CPU only; SAM2/LaMa via onnxruntime, detectors/matte via cv2.dnn. Heavy models
load lazily, and segmentation/inpaint run in background threads.
"""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

import numpy as np
from PIL import Image, ImageTk

from studio.backend import Studio, cv2, Character
from studio.cut_panel import CutPanel
from studio.preview_panel import (
    PreviewRect,
    clamp_rect,
    default_rect,
    fit_size,
    move_rect,
    resize_rect,
)

# Distinct overlay colors (RGB) per part.
PALETTE = [
    (231, 76, 60), (46, 204, 113), (52, 152, 219), (155, 89, 182),
    (241, 196, 15), (52, 73, 94), (220, 20, 60), (0, 134, 43),
]


def _color(i: int) -> tuple[int, int, int]:
    return PALETTE[i % len(PALETTE)]


# Gender overlay colors in BGR (blue=male, pink=female).
def _gender_color(gender: str, index: int) -> tuple[int, int, int]:
    shade = 1.0 - 0.18 * (index % 3)
    if gender == "male":
        base = (235, 160, 40)
    elif gender == "female":
        base = (150, 90, 235)
    else:
        base = _color(index - 1)[::-1]
    return tuple(int(c * shade) for c in base)


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Anime Cutout Studio — separate, cut parts & inpaint")
        self.st = Studio()
        self.mode = tk.StringVar(value="cut")
        self.brush = tk.IntVar(value=28)
        self.busy = False
        self.highlight_rgb = (255, 255, 255)   # overlay color of the selected part

        self.disp_img = None        # PhotoImage kept alive
        self.scale = 1.0            # image->canvas scale
        self.off = (0, 0)           # canvas offset of image top-left
        self.sel: Character | None = None
        self.hole = None            # bool mask (image space) for inpaint
        self.preview_bgr = None
        self.embedded_pv_frame = None
        self.embedded_pv_canvas = None
        self.embedded_pv_window = None
        self.embedded_pv_img = None
        self.embedded_pv_rect: PreviewRect | None = None
        self._pv_drag = None
        self._pv_resize = None
        self.delete_point_mode = False
        # rubber-band box state (generic; a callback consumes the result)
        self.box_active = False
        self._box_cb = None
        self._drag_start = None
        self._rband = None

        self._build_ui()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        bar = ttk.Frame(self.root, padding=6)
        bar.pack(side=tk.TOP, fill=tk.X)
        ttk.Button(bar, text="Open…", command=self.open_image).pack(side=tk.LEFT)
        ttk.Button(bar, text="Open project", command=self.open_project).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="Save project", command=self.save_project).pack(side=tk.LEFT)
        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)
        ttk.Button(bar, text="Auto separate", command=self.auto_separate).pack(side=tk.LEFT, padx=4)
        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)
        ttk.Radiobutton(bar, text="Cut", variable=self.mode, value="cut",
                        command=self.on_mode_change).pack(side=tk.LEFT)
        ttk.Radiobutton(bar, text="Inpaint", variable=self.mode, value="inpaint",
                        command=self.on_mode_change).pack(side=tk.LEFT)
        ttk.Radiobutton(bar, text="Brush", variable=self.mode, value="brush",
                        command=self.on_mode_change).pack(side=tk.LEFT)
        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)
        ttk.Button(bar, text="Inpaint fill", command=self.do_inpaint).pack(side=tk.LEFT)
        ttk.Button(bar, text="Clear paint", command=self.clear_hole).pack(side=tk.LEFT, padx=4)
        ttk.Label(bar, text="Brush").pack(side=tk.LEFT, padx=(8, 0))
        ttk.Scale(bar, from_=6, to=80, variable=self.brush, length=90).pack(side=tk.LEFT)
        # Selected-part highlight color (display only). A small swatch button that
        # opens a color picker.
        self.hl_swatch = tk.Button(bar, text="Highlight", width=8, relief=tk.RAISED,
                                   command=self.pick_highlight_color)
        self.hl_swatch.pack(side=tk.LEFT, padx=(8, 0))
        self._apply_swatch_color()
        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)
        ttk.Button(bar, text="Save cutout", command=self.save_cutout).pack(side=tk.LEFT)
        ttk.Button(bar, text="Save image", command=self.save_image).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="Save PSD", command=self.save_psd).pack(side=tk.LEFT)
        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)
        ttk.Button(bar, text="Preview ↗",
                   command=self.open_preview_window).pack(side=tk.LEFT)

        body = ttk.Frame(self.root)
        body.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        side = ttk.Frame(body, padding=6)
        side.pack(side=tk.LEFT, fill=tk.Y)

        # Workspace switcher: Main (original) + each isolated character. Isolated
        # workspaces edit independently of the original (add box / paint / cut
        # parts there don't affect the original, and vice-versa).
        ttk.Label(side, text="Layers / workspaces").pack(anchor=tk.W)
        self.ws_bar = ttk.Frame(side)
        self.ws_bar.pack(fill=tk.X, pady=(0, 4))
        iso_row = ttk.Frame(side)
        iso_row.pack(fill=tk.X, pady=(0, 6))
        ttk.Button(iso_row, text="⧉ Isolate", command=self.isolate_selected,
                   width=10).pack(side=tk.LEFT)
        self.merge_btn = ttk.Button(iso_row, text="Merge back",
                                    command=self.merge_active, width=11)
        self.merge_btn.pack(side=tk.LEFT, padx=4)

        # Header row: "Characters" on the left; Subject box + Add character on
        # the right. Subject = the character's name — type it then "Add character"
        # makes an empty character with that name (carve its mask by clicking /
        # +Box). While a character is selected, editing here renames it (Enter).
        # Kept distinct from a part's "Layer name" in the Cut panel below.
        chead = ttk.Frame(side)
        chead.pack(fill=tk.X)
        ttk.Label(chead, text="Characters").pack(side=tk.LEFT)
        ttk.Button(chead, text="Add character",
                   command=self.new_character_quick).pack(side=tk.RIGHT)
        self.name_var = tk.StringVar()
        self.name_entry = ttk.Entry(chead, textvariable=self.name_var, width=8)
        self.name_entry.pack(side=tk.RIGHT, padx=4)
        self.name_entry.bind("<Return>", lambda e: self.subject_action())
        ttk.Label(chead, text="Subject").pack(side=tk.RIGHT)
        self.listbox = tk.Listbox(side, width=26, height=7, exportselection=False)
        self.listbox.pack(fill=tk.X)
        self.listbox.bind("<<ListboxSelect>>", self.on_select)
        gen_row = ttk.Frame(side)
        gen_row.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(gen_row, text="Male", command=lambda: self.set_gender("male"),
                   width=6).pack(side=tk.LEFT)
        ttk.Button(gen_row, text="Female", command=lambda: self.set_gender("female"),
                   width=7).pack(side=tk.LEFT, padx=4)
        ttk.Button(gen_row, text="Re-detect",
                   command=self.redetect_genders).pack(side=tk.LEFT)

        # The single cut/layering component (visible only in Cut mode).
        # Left column now holds only: (1) characters + name + gender, then
        # (2) the cut/layering panel — the preview has moved to the bottom-right.
        self.cut_panel = CutPanel(side, self)

        # Right region: just the main canvas (the preview is a pop-out window now).
        right = ttk.Frame(body)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(right, bg="#202020", cursor="crosshair")
        self.canvas.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.canvas.bind("<Button-1>", self.on_left)
        self.canvas.bind("<Button-3>", self.on_right)
        self.canvas.bind("<B1-Motion>", self.on_left_drag)
        self.canvas.bind("<B3-Motion>", self.on_right_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_left_release)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

        self._create_embedded_preview()

        # Cutout preview: embedded bottom-right panel plus optional pop-out.
        # Both refresh from the same thumbnail source on every refresh().
        self.pv_win = None
        self.pv_canvas = None
        self.pv_img = None

        self.status = ttk.Label(self.root, text="Open an image to begin.", anchor=tk.W,
                                relief=tk.SUNKEN, padding=4)
        self.status.pack(side=tk.BOTTOM, fill=tk.X)

        self._rebuild_ws_bar()
        self.on_mode_change()

    def set_status(self, text: str):
        self.status.config(text=text)
        self.root.update_idletasks()

    # --- selected-part highlight color (display only) -----------------------
    def _apply_swatch_color(self):
        """Tint the swatch button to the current highlight color (readable text)."""
        r, g, b = self.highlight_rgb
        self.hl_swatch.config(bg=f"#{r:02x}{g:02x}{b:02x}",
                              fg="#000000" if (r + g + b) > 384 else "#ffffff",
                              activebackground=f"#{r:02x}{g:02x}{b:02x}")

    def pick_highlight_color(self):
        rgb, _hexv = colorchooser.askcolor(
            color=f"#{self.highlight_rgb[0]:02x}{self.highlight_rgb[1]:02x}"
                  f"{self.highlight_rgb[2]:02x}",
            title="Selected-part highlight color")
        if rgb is None:
            return
        self.highlight_rgb = tuple(int(c) for c in rgb)
        self._apply_swatch_color()
        self.refresh()

    # ------------------------------------------------------------- actions
    def open_image(self):
        path = filedialog.askopenfilename(
            filetypes=[("Images", "*.jpg *.jpeg *.png *.bmp *.webp"), ("All", "*.*")])
        if not path:
            return
        self.st.load_image(path)
        self.sel = None
        self.hole = None
        self.delete_point_mode = False
        self.listbox.delete(0, tk.END)
        self.name_var.set("")
        self.cut_panel.on_character_changed()
        self._rebuild_ws_bar()
        self.preview_bgr = self.st.image_bgr.copy()
        self.set_status(f"Loaded {Path(path).name}. Click 'Auto separate' or carve "
                        "a character in Cut.")
        self.refresh()

    def open_project(self):
        path = filedialog.askopenfilename(
            filetypes=[("Anime Cutout Studio", "*.acstudio"), ("All", "*.*")])
        if not path:
            return
        try:
            self.hole = self.st.load_project(path)
        except Exception as err:
            messagebox.showerror("Open project", str(err))
            self.set_status(f"Open project error: {err}")
            return
        self.delete_point_mode = False
        self.sel = self.st.characters[0] if self.st.characters else None
        self.preview_bgr = self.st.image_bgr.copy()
        self._fill_list(self.st.characters)
        if self.sel is not None:
            self.listbox.selection_set(0)
            self.name_var.set(self.sel.name)
        else:
            self.name_var.set("")
        self.cut_panel.on_character_changed()
        self._rebuild_ws_bar()
        self.set_status(f"Loaded project: {path}")
        self.refresh()

    def _run_bg(self, fn, done, failed=None):
        """Run fn() in a thread, then call done(result) on the UI thread."""
        if self.busy or self.st.image_bgr is None:
            return
        self.busy = True

        def worker():
            try:
                res = fn()
                err = None
            except Exception as e:
                res, err = None, e
            self.root.after(0, lambda: self._finish(done, res, err, failed))
        threading.Thread(target=worker, daemon=True).start()

    def _finish(self, done, res, err, failed=None):
        self.busy = False
        if err is not None:
            if failed is not None:
                failed(err)
            messagebox.showerror("Error", str(err))
            self.set_status(f"Error: {err}")
            return
        done(res)

    def subject_action(self):
        """Enter in the Subject box: rename the selected character, else add
        a new (empty) one with this name."""
        if self.sel is not None:
            self.set_character_name()
        else:
            self.new_character_quick()

    def new_character_quick(self):
        """'Add character': create a new EMPTY character named after the Subject
        box, then select it so you carve its mask by hand (left-click positive /
        right-click negative; the Cut panel's +Box adds parts under it)."""
        if self.st.image_bgr is None:
            messagebox.showinfo("Add character", "Open an image first.")
            return
        if self.mode.get() != "cut":
            self.mode.set("cut")
            self.on_mode_change()
        name = self.name_var.get().strip()
        ch = self.st.add_empty_character(name)
        self._fill_list(self.st.characters)
        self.select_character(ch)
        self.set_status(f"Added empty character {ch.name or f'#{ch.index}'}. "
                        "Left-click on it to grow its mask (right-click = not it), "
                        "or use the Cut panel to carve parts.")
        self.refresh()

    def auto_separate(self):
        if self.st.image_bgr is None:
            return
        self.set_status("Separating with SAM2… (first run loads models, ~10s)")
        self._run_bg(lambda: self.st.auto_separate(), self._after_separate)

    def _after_separate(self, chars):
        self._fill_list(chars)
        if chars:
            self.listbox.selection_set(0)
            self.sel = chars[0]
            self.name_var.set(self.sel.name)
        else:
            self.name_var.set("")
        self.cut_panel.on_character_changed()
        n_m = sum(c.gender == "male" for c in chars)
        n_f = sum(c.gender == "female" for c in chars)
        self.set_status(f"{len(chars)} characters ({n_m} male, {n_f} female). "
                        "Pick one, then cut its parts in the Cut panel.")
        self.refresh()

    def _fill_list(self, chars):
        self.listbox.delete(0, tk.END)
        for c in chars:
            self.listbox.insert(tk.END, c.label())

    def on_select(self, _evt):
        sels = self.listbox.curselection()
        if sels and self.st.characters:
            self.sel = self.st.characters[sels[0]]
            self.name_var.set(self.sel.name)
            self.cut_panel.on_character_changed()
            self.refresh()

    def select_character(self, ch: Character):
        """Programmatically select a character in the list (used after carving)."""
        self.sel = ch
        self.name_var.set(ch.name)
        if ch in self.st.characters:
            idx = self.st.characters.index(ch)
            self.listbox.selection_clear(0, tk.END)
            self.listbox.selection_set(idx)
        self.cut_panel.on_character_changed()

    # ----------------------------------------------------- workspaces / layers
    def _rebuild_ws_bar(self):
        """Redraw the workspace switcher buttons (Main + each isolated)."""
        for w in self.ws_bar.winfo_children():
            w.destroy()
        for i, ws in enumerate(self.st.workspaces):
            mark = "" if ws.is_main else " ⧉"
            txt = ("● " if i == self.st.active_idx else "○ ") + ws.name + mark
            b = ttk.Button(self.ws_bar, text=txt, width=22,
                           command=lambda idx=i: self.switch_workspace(idx))
            b.pack(fill=tk.X, pady=1)
        # Merge only makes sense on an isolated (non-main) workspace.
        state = "!disabled" if not self.st.active.is_main else "disabled"
        self.merge_btn.state([state])

    def switch_workspace(self, idx: int):
        if idx == self.st.active_idx:
            return
        self.st.set_active(idx)
        self.sel = self.st.characters[0] if self.st.characters else None
        self.name_var.set(self.sel.name if self.sel else "")
        self._fill_list(self.st.characters)
        if self.sel is not None:
            self.listbox.selection_set(0)
        self.cut_panel.on_character_changed()
        self._rebuild_ws_bar()
        self.set_status(f"Editing workspace: {self.st.active.name}"
                        + ("" if self.st.active.is_main
                           else " (isolated — independent of the original)"))
        self.refresh()

    def isolate_selected(self):
        """Move the selected character to its own independent workspace."""
        if self.sel is None:
            messagebox.showinfo("Isolate", "Pick a character to isolate first.")
            return
        if not self.st.active.is_main:
            self.set_status("Already on an isolated workspace.")
            return
        name = self.sel.name or f"#{self.sel.index}"
        new_idx = self.st.isolate_character(self.sel)
        self.set_status(f"Isolated '{name}' to its own workspace. Edits there no "
                        "longer affect the original.")
        self.switch_workspace(new_idx)          # rebuilds bar + list + refresh

    def merge_active(self):
        """Dissolve the active isolated workspace back into Main."""
        if self.st.active.is_main:
            self.set_status("Main can't be merged — pick an isolated workspace.")
            return
        name = self.st.active.name
        self.st.merge_back(self.st.active)       # set_active falls back to Main(0)
        # mirror UI to the now-active (Main) workspace
        self.sel = self.st.characters[0] if self.st.characters else None
        self.name_var.set(self.sel.name if self.sel else "")
        self._fill_list(self.st.characters)
        self.cut_panel.on_character_changed()
        self._rebuild_ws_bar()
        self.set_status(f"Merged '{name}' back into Main.")
        self.refresh()

    # --------------------------------------------------------- mode switch
    def on_mode_change(self):
        self.cancel_box()
        self.delete_point_mode = False
        self.canvas.config(cursor="crosshair")
        # Cut and Brush both need the part tree (Brush edits the selected part).
        if self.mode.get() in ("cut", "brush"):
            self.cut_panel.show()
        else:
            self.cut_panel.hide()
        if self.mode.get() == "brush":
            self.set_status("Brush: pick a part, then left-drag to add / "
                            "right-drag to erase its mask (bypasses SAM2).")
        self.refresh()

    # ----------------------------------------------------- character labels
    def set_character_name(self):
        if self.sel is None:
            return
        self.sel.name = self.name_var.get().strip()
        idx = self.st.characters.index(self.sel)
        self._fill_list(self.st.characters)
        self.listbox.selection_clear(0, tk.END)
        self.listbox.selection_set(idx)
        self.cut_panel.fill_tree()
        self.set_status(f"Renamed #{self.sel.index} to {self.sel.name or '(blank)'}.")
        self.refresh()

    def set_gender(self, gender: str):
        if self.sel is None:
            return
        self.sel.gender = gender
        self.sel.gender_conf = 1.0
        idx = self.st.characters.index(self.sel)
        self._fill_list(self.st.characters)
        self.listbox.selection_clear(0, tk.END)
        self.listbox.selection_set(idx)
        self.refresh()

    def redetect_genders(self):
        if not self.st.characters:
            return
        self.set_status("Re-detecting genders (WD tagger)…")
        self._run_bg(lambda: self.st.classify_genders(),
                     lambda _: (self._fill_list(self.st.characters), self.refresh()))

    def toggle_delete_point(self):
        """Toggle 'click near a point to remove it' (owns cursor + flag)."""
        if self.st.image_bgr is None:
            return
        self.delete_point_mode = not self.delete_point_mode
        if self.delete_point_mode:
            self.cancel_box()
            self.canvas.config(cursor="target")
            self.set_status("Delete point: click near a green/red point to remove it.")
        else:
            self.canvas.config(cursor="crosshair")

    # ---------------------------------------------- generic rubber-band box
    def begin_box(self, on_done):
        """Start a canvas rubber-band; on release, call on_done(image_box) — or
        on_done(None) if the box was too small / cancelled."""
        self.box_active = True
        self._box_cb = on_done
        self.delete_point_mode = False
        self.canvas.config(cursor="tcross")

    def cancel_box(self):
        if self._rband is not None:
            self.canvas.delete(self._rband)
        self._rband = None
        self._drag_start = None
        if self.box_active and self._box_cb is not None:
            cb, self._box_cb = self._box_cb, None
            self.box_active = False
            self.canvas.config(cursor="crosshair")
            cb(None)
        else:
            self.box_active = False
            self._box_cb = None

    # --------------------------------------------------- coordinate mapping
    def _canvas_to_image(self, cx, cy):
        ox, oy = self.off
        return int((cx - ox) / self.scale), int((cy - oy) / self.scale)

    def _in_image(self, ix, iy):
        h, w = self.st.image_bgr.shape[:2]
        return 0 <= ix < w and 0 <= iy < h

    # --------------------------------------------------------- click events
    def _resegment_target(self):
        """Cut mode: edit the selected part (else character) via CutPanel."""
        return self.cut_panel.resegment_target()

    def on_left(self, evt):
        if self.st.image_bgr is None or self.busy:
            return
        if self.box_active:                     # start the rubber-band box
            self._drag_start = (evt.x, evt.y)
            self._rband = self.canvas.create_rectangle(
                evt.x, evt.y, evt.x, evt.y, outline="#00ff00", width=2)
            return
        ix, iy = self._canvas_to_image(evt.x, evt.y)
        if not self._in_image(ix, iy):
            return
        if self.mode.get() == "cut":
            target, reseg = self._resegment_target()
            if target is None:
                self.set_status("Pick a character (or a part) first.")
                return
            if self.delete_point_mode or (evt.state & 0x0001):
                self.delete_nearest_point(ix, iy)
                return
            target.pos_points.append((ix, iy))
            self.set_status(f"{target.label()}: +positive ({ix},{iy}); re-segmenting…")
            self._run_bg(reseg, lambda _: self._after_point_edit())
        elif self.mode.get() == "brush":
            self._brush_part(ix, iy, add=True)
        else:
            self._paint(ix, iy)

    def on_right(self, evt):
        if self.st.image_bgr is None or self.busy:
            return
        ix, iy = self._canvas_to_image(evt.x, evt.y)
        if not self._in_image(ix, iy):
            return
        if self.mode.get() == "brush":          # right-drag = erase from the part
            self._brush_part(ix, iy, add=False)
            return
        if self.mode.get() != "cut":
            return
        target, reseg = self._resegment_target()
        if target is None:
            return
        if self.delete_point_mode or (evt.state & 0x0001):
            self.delete_nearest_point(ix, iy)
            return
        target.neg_points.append((ix, iy))
        self.set_status(f"{target.label()}: -negative ({ix},{iy}); re-segmenting…")
        self._run_bg(reseg, lambda _: self._after_point_edit())

    def delete_nearest_point(self, ix, iy):
        target, reseg = self._resegment_target()
        if target is None:
            return
        max_distance = max(10.0, 16.0 / max(self.scale, 0.01))
        removed = target.remove_nearest_point(ix, iy, max_distance=max_distance)
        if removed is None:
            self.set_status("No point close enough to delete.")
            return
        kind, point = removed
        self.set_status(f"{target.label()}: deleted {kind} point {point}.")
        self._run_bg(reseg, lambda _: self._after_point_edit())

    def _after_point_edit(self):
        self.cut_panel.fill_tree()
        self.refresh()

    def on_left_drag(self, evt):
        if self.box_active and self._drag_start is not None:
            self.canvas.coords(self._rband, *self._drag_start, evt.x, evt.y)
            return
        if self.st.image_bgr is None:
            return
        ix, iy = self._canvas_to_image(evt.x, evt.y)
        if not self._in_image(ix, iy):
            return
        if self.mode.get() == "inpaint":
            self._paint(ix, iy)
        elif self.mode.get() == "brush":
            self._brush_part(ix, iy, add=True)

    def on_right_drag(self, evt):
        if self.st.image_bgr is None or self.mode.get() != "brush":
            return
        ix, iy = self._canvas_to_image(evt.x, evt.y)
        if self._in_image(ix, iy):
            self._brush_part(ix, iy, add=False)

    def on_left_release(self, evt):
        if not (self.box_active and self._drag_start is not None):
            return
        x0i, y0i = self._canvas_to_image(*self._drag_start)
        x1i, y1i = self._canvas_to_image(evt.x, evt.y)
        if self._rband is not None:
            self.canvas.delete(self._rband)
        self._rband = None
        self._drag_start = None
        self.box_active = False
        self.canvas.config(cursor="crosshair")
        cb, self._box_cb = self._box_cb, None
        box = (x0i, y0i, x1i, y1i)
        if cb is not None:
            cb(box if abs(x1i - x0i) >= 3 and abs(y1i - y0i) >= 3 else None)

    def _paint(self, ix, iy):
        h, w = self.st.image_bgr.shape[:2]
        if self.hole is None or self.hole.shape != (h, w):
            self.hole = np.zeros((h, w), bool)
        r = max(1, int(self.brush.get()))
        disk = np.zeros((h, w), np.uint8)
        cv2.circle(disk, (ix, iy), r, 1, -1)
        self.hole |= disk.astype(bool)
        self.refresh()

    def _brush_part(self, ix, iy, add: bool):
        """Hard-edit the selected part's mask directly with a brush disk, bypassing
        SAM2: left-drag adds (prob=1), right-drag erases (prob=0). Works anywhere,
        including outside the current blob — for free-hand fixes SAM2 can't make."""
        part = self.cut_panel.sel_part
        if part is None:
            self.set_status("Brush: select a part in the tree first.")
            return
        h, w = self.st.image_bgr.shape[:2]
        if part.prob is None or part.prob.shape != (h, w):
            part.prob = np.zeros((h, w), np.float32)
        r = max(1, int(self.brush.get()))
        disk = np.zeros((h, w), np.uint8)
        cv2.circle(disk, (ix, iy), r, 1, -1)
        part.prob[disk.astype(bool)] = 1.0 if add else 0.0
        self.refresh()

    def clear_hole(self):
        self.hole = None
        self.refresh()

    def do_inpaint(self):
        if self.st.image_bgr is None or self.hole is None or not self.hole.any():
            messagebox.showinfo("Inpaint", "Paint over the occluded area first (Inpaint mode).")
            return
        self.set_status("Inpainting with LaMa… (first run loads the model)")
        hole = self.hole.copy()
        before = self.st.image_bgr.copy()
        self._run_bg(
            lambda: self.st.inpaint(hole),
            lambda bgr: self._after_inpaint(before, hole, bgr),
        )

    def _after_inpaint(self, before_bgr, hole, bgr):
        self.st.image_bgr = bgr
        self._encoded_dirty()
        self.st._save_active()         # persist the baked image to this workspace
        mean_change = self.st.inpaint_mean_change(before_bgr, bgr, hole)
        if mean_change < 2.0:
            self.hole = hole
            self.set_status(
                "Inpaint had little visible effect: blank areas lack context. "
                "Paint across an edge near existing pixels.")
        else:
            self.hole = None
            self.set_status(f"Inpaint done (mean mask change {mean_change:.1f}). "
                            "Re-cut if you want masks to follow the fill.")
        self.refresh()

    def _encoded_dirty(self):
        # The pixels changed (e.g. inpaint baked in) -> drop the image-dependent
        # caches (SAM2 encoding + foreground matte) so a re-segment uses the new
        # image, not a stale matte.
        self.st.invalidate_image_caches()

    # ----------------------------------------------------------- rendering
    def refresh(self):
        if self.st.image_bgr is None:
            return
        base = self.st.image_bgr.copy()

        if self.mode.get() in ("cut", "brush"):
            sel_part = self.cut_panel.sel_part
            if self.sel is not None and self.st.parts.get(self.sel.index):
                # parts of the selected character (overlapping, z-ordered)
                parts = list(self.st.iter_parts(self.sel))
                tint = base.copy()
                for i, p in enumerate(parts):
                    if p.prob is None:
                        continue
                    m = p.prob > 0.5
                    col = self.highlight_rgb if p is sel_part else _color(i)
                    tint[m] = col[::-1]
                cv2.addWeighted(tint, 0.45, base, 0.55, 0, dst=base)
            elif self.st.characters:
                # no parts yet -> show character masks (gender-tinted)
                labels = self.st.label_map()
                tint = base.copy()
                for c in self.st.characters:
                    tint[labels == c.index] = _gender_color(c.gender, c.index)
                cv2.addWeighted(tint, 0.45, base, 0.55, 0, dst=base)
            # SAM2 points + box of the active edit target (Cut mode only — Brush
            # is hand-painting, those prompts don't apply).
            target = sel_part if sel_part is not None else self.sel
            if target is not None and self.mode.get() == "cut":
                for (px, py) in target.pos_points:
                    cv2.circle(base, (px, py), 6, (0, 255, 0), -1)
                    cv2.circle(base, (px, py), 6, (0, 0, 0), 1)
                for (px, py) in target.neg_points:
                    cv2.drawMarker(base, (px, py), (0, 0, 255),
                                   cv2.MARKER_TILTED_CROSS, 14, 2)
                x0, y0, x1, y1 = target.box
                cv2.rectangle(base, (x0, y0), (x1, y1), (255, 255, 255), 1)

        if self.mode.get() == "inpaint" and self.hole is not None:
            red = base.copy(); red[self.hole] = (0, 0, 255)
            cv2.addWeighted(red, 0.5, base, 0.5, 0, dst=base)

        self._show(base)
        self._update_preview()

    # ----------------------------------------------------- cutout preview
    def _canvas_wh(self) -> tuple[int, int]:
        return (max(self.canvas.winfo_width(), 1),
                max(self.canvas.winfo_height(), 1))

    def _create_embedded_preview(self):
        self.embedded_pv_frame = tk.Frame(self.canvas, bg="#303030", bd=1,
                                          relief=tk.RIDGE)
        header = tk.Frame(self.embedded_pv_frame, bg="#3b3b3b", height=24)
        header.pack(side=tk.TOP, fill=tk.X)
        title = tk.Label(header, text="Preview", bg="#3b3b3b", fg="#f0f0f0",
                         anchor=tk.W, padx=6)
        title.pack(side=tk.LEFT, fill=tk.X, expand=True)
        pop_btn = ttk.Button(header, text="↗", width=3,
                             command=self.open_preview_window)
        pop_btn.pack(side=tk.RIGHT, padx=2, pady=1)

        self.embedded_pv_canvas = tk.Canvas(self.embedded_pv_frame, bg="#2a2a2a",
                                            highlightthickness=0)
        self.embedded_pv_canvas.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.embedded_pv_canvas.bind("<Configure>", lambda _e: self._update_preview())

        grip = tk.Label(self.embedded_pv_frame, text="◢", bg="#2a2a2a",
                        fg="#d0d0d0", cursor="size_nw_se", padx=1, pady=0)
        grip.place(relx=1.0, rely=1.0, anchor=tk.SE)

        for widget in (header, title):
            widget.bind("<ButtonPress-1>", self._start_preview_move)
            widget.bind("<B1-Motion>", self._drag_preview_move)
            widget.bind("<ButtonRelease-1>",
                        lambda _e: setattr(self, "_pv_drag", None))
        grip.bind("<ButtonPress-1>", self._start_preview_resize)
        grip.bind("<B1-Motion>", self._drag_preview_resize)
        grip.bind("<ButtonRelease-1>",
                  lambda _e: setattr(self, "_pv_resize", None))

        self.embedded_pv_window = self.canvas.create_window(
            0, 0, anchor=tk.NW, window=self.embedded_pv_frame,
            tags=("preview_panel",)
        )
        self._place_embedded_preview()

    def _place_embedded_preview(self):
        if self.embedded_pv_frame is None or self.embedded_pv_window is None:
            return
        cw, ch = self._canvas_wh()
        if self.embedded_pv_rect is None and (cw <= 10 or ch <= 10):
            return
        if self.embedded_pv_rect is None:
            self.embedded_pv_rect = default_rect(cw, ch)
        else:
            self.embedded_pv_rect = clamp_rect(self.embedded_pv_rect, cw, ch)
        r = self.embedded_pv_rect
        self.embedded_pv_frame.configure(width=r.w, height=r.h)
        self.embedded_pv_frame.pack_propagate(False)
        self.canvas.coords(self.embedded_pv_window, r.x, r.y)
        self.canvas.itemconfigure(self.embedded_pv_window, width=r.w, height=r.h)
        self.canvas.tag_raise(self.embedded_pv_window)

    def _on_canvas_configure(self, _event):
        self._place_embedded_preview()
        self.refresh()

    def _start_preview_move(self, event):
        self._pv_drag = (event.x_root, event.y_root, self.embedded_pv_rect)

    def _drag_preview_move(self, event):
        if self._pv_drag is None:
            return
        sx, sy, rect = self._pv_drag
        if rect is None:
            self._place_embedded_preview()
            return
        cw, ch = self._canvas_wh()
        self.embedded_pv_rect = move_rect(rect, event.x_root - sx,
                                          event.y_root - sy, cw, ch)
        self._place_embedded_preview()

    def _start_preview_resize(self, event):
        self._pv_resize = (event.x_root, event.y_root, self.embedded_pv_rect)

    def _drag_preview_resize(self, event):
        if self._pv_resize is None:
            return
        sx, sy, rect = self._pv_resize
        if rect is None:
            self._place_embedded_preview()
            return
        cw, ch = self._canvas_wh()
        self.embedded_pv_rect = resize_rect(rect, event.x_root - sx,
                                            event.y_root - sy, cw, ch)
        self._place_embedded_preview()
        self._update_preview()

    def _cutout_thumb_bgr(self):
        if self.st.image_bgr is None:
            return None
        sel_part = (self.cut_panel.sel_part
                    if self.mode.get() in ("cut", "brush") else None)
        if sel_part is not None and sel_part.prob is not None:
            bgra = self.st.part_cutout_rgba(sel_part)
        elif self.sel is not None and self.sel.prob is not None:
            bgra = self.st.cutout_rgba(self.sel)
        else:
            return None
        alpha = bgra[:, :, 3]
        ys, xs = np.where(alpha > 8)
        if xs.size == 0:
            return None
        x0, x1 = xs.min(), xs.max() + 1
        y0, y1 = ys.min(), ys.max() + 1
        m = 8
        x0, y0 = max(0, x0 - m), max(0, y0 - m)
        x1, y1 = min(bgra.shape[1], x1 + m), min(bgra.shape[0], y1 + m)
        crop = bgra[y0:y1, x0:x1]
        board = self._checkerboard(crop.shape[0], crop.shape[1])
        a = crop[:, :, 3:4].astype(np.float32) / 255.0
        comp = crop[:, :, :3].astype(np.float32) * a + board.astype(np.float32) * (1 - a)
        return comp.astype(np.uint8)

    def _fit_to_canvas(self, canvas, bgr):
        cw = max(canvas.winfo_width(), 10)
        ch = max(canvas.winfo_height(), 10)
        h, w = bgr.shape[:2]
        nw, nh = fit_size(w, h, cw, ch)
        resized = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        img = ImageTk.PhotoImage(Image.fromarray(rgb))
        canvas.delete("all")
        canvas.create_image(cw // 2, ch // 2, image=img)
        return img

    def _draw_empty_preview(self, canvas):
        canvas.delete("all")
        cw = max(canvas.winfo_width(), 10)
        ch = max(canvas.winfo_height(), 10)
        canvas.create_text(cw // 2, ch // 2, text="No preview",
                           fill="#b8b8b8")

    def _update_preview(self):
        """Live-update embedded and pop-out preview canvases."""
        thumb = self._cutout_thumb_bgr()
        if self.embedded_pv_canvas is not None:
            if thumb is None:
                self._draw_empty_preview(self.embedded_pv_canvas)
                self.embedded_pv_img = None
            else:
                self.embedded_pv_img = self._fit_to_canvas(
                    self.embedded_pv_canvas, thumb)
        if self.pv_win is None or self.pv_canvas is None:
            return
        if thumb is None:
            self._draw_empty_preview(self.pv_canvas)
            self.pv_img = None
            return
        self.pv_img = self._fit_to_canvas(self.pv_canvas, thumb)

    def open_preview_window(self):
        if self.pv_win is not None and tk.Toplevel.winfo_exists(self.pv_win):
            self.pv_win.lift(); self.pv_win.focus_force()
            return
        self.pv_win = tk.Toplevel(self.root)
        self.pv_win.title("Cutout preview — drag corner to resize")
        self.pv_win.geometry("420x560")
        self.pv_canvas = tk.Canvas(self.pv_win, bg="#2a2a2a", highlightthickness=0)
        self.pv_canvas.pack(fill=tk.BOTH, expand=True)
        self.pv_canvas.bind("<Configure>", lambda e: self._update_preview())
        self.pv_win.protocol("WM_DELETE_WINDOW", self._close_preview_window)
        self._update_preview()

    def _close_preview_window(self):
        if self.pv_win is not None:
            self.pv_win.destroy()
        self.pv_win = self.pv_canvas = self.pv_img = None

    @staticmethod
    def _checkerboard(h, w, cell=12):
        board = np.zeros((h, w, 3), np.uint8)
        light, dark = 200, 160
        yy, xx = np.mgrid[0:h, 0:w]
        mask = ((yy // cell) + (xx // cell)) % 2 == 0
        board[mask] = light
        board[~mask] = dark
        return board

    def _show(self, bgr):
        cw = max(self.canvas.winfo_width(), 10)
        ch = max(self.canvas.winfo_height(), 10)
        h, w = bgr.shape[:2]
        self.scale = min(cw / w, ch / h)
        nw, nh = max(1, int(w * self.scale)), max(1, int(h * self.scale))
        self.off = ((cw - nw) // 2, (ch - nh) // 2)
        rgb = cv2.cvtColor(cv2.resize(bgr, (nw, nh)), cv2.COLOR_BGR2RGB)
        self.disp_img = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.canvas.delete("main_image")
        self.canvas.create_image(self.off[0], self.off[1], anchor=tk.NW,
                                 image=self.disp_img, tags=("main_image",))
        self._place_embedded_preview()

    # --------------------------------------------------------------- saving
    def save_cutout(self):
        if self.sel is None:
            messagebox.showinfo("Save", "Pick a character first.")
            return
        g = self.sel.gender if self.sel.gender != "?" else "char"
        path = filedialog.asksaveasfilename(
            defaultextension=".png", initialfile=f"{g}_{self.sel.index}.png",
            filetypes=[("PNG", "*.png")])
        if not path:
            return
        cv2.imwrite(path, self.st.cutout_rgba(self.sel))
        self.set_status(f"Saved cutout: {path}")

    def save_image(self):
        if self.st.image_bgr is None:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".png", initialfile="edited.png",
            filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg")])
        if not path:
            return
        cv2.imwrite(path, self.st.image_bgr)
        self.set_status(f"Saved image: {path}")

    def save_psd(self):
        """Export all characters' part trees as a layered PSD (Spine import)."""
        # Characters may live on isolated workspaces, not the active one.
        if self.st.image_bgr is None or not self.st.has_exportable_characters():
            messagebox.showinfo("Save PSD", "Separate characters (and cut parts) first.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".psd", initialfile="parts.psd",
            filetypes=[("Photoshop", "*.psd")])
        if not path:
            return
        try:
            from studio.psd_export import export_parts_psd
            export_parts_psd(self.st, path)
        except Exception as err:
            messagebox.showerror("Save PSD", str(err))
            self.set_status(f"Save PSD error: {err}")
            return
        self.set_status(f"Saved layered PSD: {path}")

    def save_project(self):
        if self.st.image_bgr is None:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".acstudio",
            initialfile="cutout_project.acstudio",
            filetypes=[("Anime Cutout Studio", "*.acstudio"), ("All", "*.*")])
        if not path:
            return
        try:
            self.st.save_project(path, hole=self.hole)
        except Exception as err:
            messagebox.showerror("Save project", str(err))
            self.set_status(f"Save project error: {err}")
            return
        self.set_status(f"Saved project: {path}")


def main():
    root = tk.Tk()
    root.geometry("1180x780")
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
