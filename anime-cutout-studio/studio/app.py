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
        self.scale = 1.0            # effective image->canvas scale (fit * zoom)
        self.off = (0, 0)           # canvas offset of image top-left (px)
        # View navigation: zoom is a user multiplier over the fit-to-canvas scale
        # (1.0 == fit). pan is an extra offset in canvas px applied on top of the
        # centered layout, letting the user scroll around when zoomed in.
        self.zoom = 1.0
        self.pan = [0, 0]
        self._min_zoom = 0.1
        self._max_zoom = 16.0
        self._pan_drag = None       # (start_x, start_y, pan0) while panning
        self._space_pan = False     # spacebar-held pan mode
        self.zoom_var = None        # tk.DoubleVar for the slider (built later)
        self.nav_canvas = None      # navigator minimap canvas
        self.nav_img = None         # PhotoImage for the minimap
        self.nav_window = None      # canvas window item hosting the navigator
        self._nav_drag = False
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
        # Two compact rows keep every command visible on 1280px-wide displays.
        # The old single row overflowed past the right edge, which also made
        # complete-window documentation screenshots impossible at that size.
        primary = ttk.Frame(bar)
        primary.pack(side=tk.TOP, fill=tk.X)
        tools = ttk.Frame(bar)
        tools.pack(side=tk.TOP, fill=tk.X, pady=(4, 0))

        ttk.Button(primary, text="Open…", command=self.open_image).pack(side=tk.LEFT)
        ttk.Button(primary, text="Open project", command=self.open_project).pack(side=tk.LEFT, padx=4)
        ttk.Button(primary, text="Save project", command=self.save_project).pack(side=tk.LEFT)
        ttk.Separator(primary, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)
        ttk.Button(primary, text="Auto separate", command=self.auto_separate).pack(side=tk.LEFT, padx=4)
        ttk.Separator(primary, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)
        ttk.Radiobutton(primary, text="Cut", variable=self.mode, value="cut",
                        command=self.on_mode_change).pack(side=tk.LEFT)
        ttk.Radiobutton(primary, text="Inpaint", variable=self.mode, value="inpaint",
                        command=self.on_mode_change).pack(side=tk.LEFT)
        ttk.Radiobutton(primary, text="Brush", variable=self.mode, value="brush",
                        command=self.on_mode_change).pack(side=tk.LEFT)
        ttk.Separator(primary, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)
        ttk.Button(primary, text="Preview ↗",
                   command=self.open_preview_window).pack(side=tk.LEFT)

        ttk.Button(tools, text="Inpaint fill", command=self.do_inpaint).pack(side=tk.LEFT)
        ttk.Button(tools, text="Clear paint", command=self.clear_hole).pack(side=tk.LEFT, padx=4)
        ttk.Label(tools, text="Brush").pack(side=tk.LEFT, padx=(8, 0))
        ttk.Scale(tools, from_=6, to=80, variable=self.brush, length=90).pack(side=tk.LEFT)
        # Selected-part highlight color (display only). A small swatch button that
        # opens a color picker.
        self.hl_swatch = tk.Button(tools, text="Highlight", width=8, relief=tk.RAISED,
                                   command=self.pick_highlight_color)
        self.hl_swatch.pack(side=tk.LEFT, padx=(8, 0))
        self._apply_swatch_color()
        ttk.Separator(tools, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)
        ttk.Button(tools, text="Save cutout", command=self.save_cutout).pack(side=tk.LEFT)
        ttk.Button(tools, text="Save image", command=self.save_image).pack(side=tk.LEFT, padx=4)
        ttk.Button(tools, text="Save PSD", command=self.save_psd).pack(side=tk.LEFT)

        body = ttk.Frame(self.root)
        body.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        # Left column is a *scrollable* region so tall content (many characters,
        # the cut panel, tree) never spills off-screen when the window is small
        # or maximized on a short display. A Canvas hosts an inner frame; a
        # vertical scrollbar + mouse-wheel scroll it.
        side_wrap = ttk.Frame(body)
        side_wrap.pack(side=tk.LEFT, fill=tk.Y)
        side_canvas = tk.Canvas(side_wrap, width=270, highlightthickness=0,
                                borderwidth=0)
        self.side_canvas = side_canvas
        side_scroll = ttk.Scrollbar(side_wrap, orient=tk.VERTICAL,
                                    command=side_canvas.yview)
        side_canvas.configure(yscrollcommand=side_scroll.set)
        side_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        side_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        side = ttk.Frame(side_canvas, padding=6)
        _side_win = side_canvas.create_window((0, 0), window=side, anchor=tk.NW)

        def _side_configure(_e=None):
            side_canvas.configure(scrollregion=side_canvas.bbox("all"))
            # keep the inner frame the canvas width so children fill horizontally
            side_canvas.itemconfigure(_side_win, width=side_canvas.winfo_width())
        side.bind("<Configure>", _side_configure)
        side_canvas.bind("<Configure>", _side_configure)

        def _side_wheel(evt):
            # Only scroll the side column when the pointer is actually over it, so
            # this never steals the main image-canvas zoom wheel.
            wx = side_canvas.winfo_rootx()
            ww = side_canvas.winfo_width()
            if not (wx <= evt.x_root <= wx + ww):
                return
            if getattr(evt, "num", None) == 4:
                side_canvas.yview_scroll(-1, "units")
            elif getattr(evt, "num", None) == 5:
                side_canvas.yview_scroll(1, "units")
            else:
                side_canvas.yview_scroll(-1 if evt.delta > 0 else 1, "units")
            return "break"
        self._side_wheel = _side_wheel   # bound to root after canvas wheel (below)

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
        self._register_spinetree_drag(self.listbox, lambda: self.sel)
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
        # Wheel zoom (Windows/Mac use <MouseWheel>; X11 uses Button-4/5).
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Button-4>", self._on_wheel)
        self.canvas.bind("<Button-5>", self._on_wheel)
        # Pan: middle-drag, or hold Space then left-drag (CSP/PS style).
        self.canvas.bind("<ButtonPress-2>", self._on_pan_start)
        self.canvas.bind("<B2-Motion>", self._on_pan_move)
        self.canvas.bind("<ButtonRelease-2>", self._on_pan_end)
        # Spacebar toggles hand/pan mode; bound on root so it works canvas-wide.
        self.root.bind("<KeyPress-space>", self._on_space_down)
        self.root.bind("<KeyRelease-space>", self._on_space_up)
        # Left column scroll wheel (gated by pointer-over-side inside the handler,
        # so it never conflicts with the main-canvas zoom wheel above).
        if getattr(self, "_side_wheel", None) is not None:
            self.root.bind("<MouseWheel>", self._side_wheel, add="+")
            self.root.bind("<Button-4>", self._side_wheel, add="+")
            self.root.bind("<Button-5>", self._side_wheel, add="+")

        self._create_embedded_preview()
        self._create_nav_overlay()

        # Cutout preview: embedded bottom-right panel plus optional pop-out.
        # Both refresh from the same thumbnail source on every refresh().
        self.pv_win = None
        self.pv_canvas = None
        self.pv_img = None
        # Pop-out preview: selectable transparency background + independent
        # zoom/pan (the embedded thumb always fits; only the pop-out navigates).
        self.pv_bg = "checker"
        self.pv_zoom = 1.0
        self.pv_pan = [0, 0]
        self._pv_pan_drag = None
        self.pv_zoom_lbl = None

        self.status = ttk.Label(self.root, text="Open an image to begin.", anchor=tk.W,
                                relief=tk.SUNKEN, padding=4)
        # Insert it before the expanding body in pack order so it always owns a
        # visible bottom strip, even on short displays.
        self.status.pack(side=tk.BOTTOM, fill=tk.X, before=body)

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
        self.zoom = 1.0; self.pan = [0, 0]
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
        self.zoom = 1.0; self.pan = [0, 0]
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

    def _register_spinetree_drag(self, widget, resolve_node):
        """Make ``widget`` drag out a ``.spinetree.json`` for the node returned by
        ``resolve_node()`` (a Character or Part) — the spine2d editor reads it and
        builds a bone tree. Single file on purpose: multi-file OLE drags into
        Chromium are unreliable. To hand a cutout to a paint app, use the
        "Save cutout" button (it writes a tight-cropped PNG). No-ops w/o tkdnd."""
        from .spinetree_drag import register_node_drag_source
        from .spinetree_export import write_spinetree_tempfile

        def build(node):
            soft = getattr(self.cut_panel, "soft_export", True) if self.cut_panel else True
            return str(write_spinetree_tempfile(self.st, node, soft=soft))

        register_node_drag_source(widget, resolve_node, build)

    def _register_png_drag(self, widget, resolve_node):
        """Make ``widget`` drag out a tight-cropped ``.png`` of ``resolve_node()``
        — for dropping the cutout into paint apps (Paint, Krita, …). Single file,
        so it never interferes with the editor's json drag. No-ops w/o tkdnd."""
        from .spinetree_drag import register_node_drag_source
        from .spinetree_export import write_cutout_png_tempfile

        def build(node):
            return write_cutout_png_tempfile(self.st, node, soft=True)  # None if empty

        register_node_drag_source(widget, resolve_node, build)

    def _preview_drag_node(self):
        """The node the preview currently shows — the drag-to-paint source."""
        if self.mode.get() in ("cut", "brush") and self.cut_panel.sel_part is not None:
            return self.cut_panel.sel_part
        return self.sel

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
        if self._space_pan:                     # space held -> pan with left drag
            self._on_pan_start(evt)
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
        if self._space_pan and self._pan_drag is not None:  # space+drag pan
            self._on_pan_move(evt)
            return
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
        if self._pan_drag is not None:          # end a space+left-drag pan
            self._on_pan_end(evt)
            return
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

        title.config(text="Preview  (drag → paint app)")
        self.embedded_pv_canvas = tk.Canvas(self.embedded_pv_frame, bg="#2a2a2a",
                                            highlightthickness=0, cursor="hand2")
        self.embedded_pv_canvas.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.embedded_pv_canvas.bind("<Configure>", lambda _e: self._update_preview())
        # Drag the preview image out as a tight-cropped PNG (for Paint/Krita/…).
        self._register_png_drag(self.embedded_pv_canvas, self._preview_drag_node)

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
        if self.nav_canvas is not None:
            self._place_nav_overlay()
        self._clamp_pan()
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

    # Background options for previewing transparency. Solid colors help spot
    # leftover/hollow cutting; magenta is the classic "any stray transparency
    # screams at you" backdrop. Values are BGR (OpenCV order).
    PV_BACKGROUNDS = {
        "checker": None,                    # the checkerboard (special-cased)
        "black":   (0, 0, 0),
        "white":   (255, 255, 255),
        "gray":    (128, 128, 128),
        "magenta": (255, 0, 255),
        "green":   (0, 255, 0),
    }

    def _pv_background(self, h, w):
        """The backdrop (BGR, HxWx3) for the chosen preview background mode."""
        mode = getattr(self, "pv_bg", "checker")
        if mode == "checker" or mode not in self.PV_BACKGROUNDS:
            return self._checkerboard(h, w)
        color = self.PV_BACKGROUNDS[mode]
        board = np.empty((h, w, 3), np.uint8)
        board[:, :] = color
        return board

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
        board = self._pv_background(crop.shape[0], crop.shape[1])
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
        self.pv_img = self._render_popout(thumb)

    def _render_popout(self, bgr):
        """Draw ``bgr`` into the pop-out canvas honoring pv_zoom / pv_pan.

        zoom == 1.0 fits the image to the canvas (like the embedded thumb);
        higher zoom shows it larger, pannable by dragging."""
        canvas = self.pv_canvas
        cw = max(canvas.winfo_width(), 10)
        ch = max(canvas.winfo_height(), 10)
        h, w = bgr.shape[:2]
        fit = min(cw / w, ch / h)
        scale = fit * self.pv_zoom
        nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
        interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_NEAREST
        resized = cv2.resize(bgr, (nw, nh), interpolation=interp)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        img = ImageTk.PhotoImage(Image.fromarray(rgb))
        canvas.delete("all")
        cx = cw // 2 + int(self.pv_pan[0])
        cy = ch // 2 + int(self.pv_pan[1])
        canvas.create_image(cx, cy, image=img)
        if self.pv_zoom_lbl is not None:
            self.pv_zoom_lbl.config(text=f"{int(round(self.pv_zoom * 100))}%")
        return img

    def open_preview_window(self):
        if self.pv_win is not None and tk.Toplevel.winfo_exists(self.pv_win):
            self.pv_win.lift(); self.pv_win.focus_force()
            return
        self.pv_win = tk.Toplevel(self.root)
        self.pv_win.title("Cutout preview — wheel to zoom, drag to pan")
        self.pv_win.geometry("460x620")
        self.pv_win.minsize(240, 240)

        # Toolbar: transparency background + zoom controls.
        bar = tk.Frame(self.pv_win, bg="#2b2b2b")
        bar.pack(side=tk.TOP, fill=tk.X)
        tk.Label(bar, text="BG:", bg="#2b2b2b", fg="#ddd").pack(side=tk.LEFT, padx=(6, 2))
        swatches = {"checker": "#c8c8c8", "black": "#000000", "white": "#ffffff",
                    "gray": "#808080", "magenta": "#ff00ff", "green": "#00ff00"}
        self._pv_bg_btns = {}
        for mode, hexc in swatches.items():
            b = tk.Button(bar, width=2, bg=hexc,
                          relief=(tk.SUNKEN if mode == self.pv_bg else tk.RAISED),
                          command=lambda m=mode: self._set_pv_bg(m))
            b.pack(side=tk.LEFT, padx=1, pady=3)
            self._pv_bg_btns[mode] = b
        # Zoom controls on the right.
        tk.Button(bar, text="Fit", bg="#3b3b3b", fg="#eee", bd=0,
                  command=self._pv_reset_view).pack(side=tk.RIGHT, padx=(2, 6))
        tk.Button(bar, text="+", width=2, bg="#3b3b3b", fg="#eee", bd=0,
                  command=lambda: self._pv_set_zoom(self.pv_zoom * 1.25)).pack(side=tk.RIGHT)
        self.pv_zoom_lbl = tk.Label(bar, text="100%", width=6, bg="#2b2b2b",
                                    fg="#ddd", anchor=tk.CENTER)
        self.pv_zoom_lbl.pack(side=tk.RIGHT)
        tk.Button(bar, text="−", width=2, bg="#3b3b3b", fg="#eee", bd=0,
                  command=lambda: self._pv_set_zoom(self.pv_zoom / 1.25)).pack(side=tk.RIGHT)

        self.pv_canvas = tk.Canvas(self.pv_win, bg="#2a2a2a", highlightthickness=0)
        self.pv_canvas.pack(fill=tk.BOTH, expand=True)
        self.pv_canvas.bind("<Configure>", lambda e: self._update_preview())
        self.pv_canvas.bind("<MouseWheel>", self._pv_on_wheel)
        self.pv_canvas.bind("<Button-4>", self._pv_on_wheel)
        self.pv_canvas.bind("<Button-5>", self._pv_on_wheel)
        self.pv_canvas.bind("<ButtonPress-1>", self._pv_pan_start)
        self.pv_canvas.bind("<B1-Motion>", self._pv_pan_move)
        self.pv_canvas.bind("<ButtonRelease-1>", self._pv_pan_end)
        self.pv_win.protocol("WM_DELETE_WINDOW", self._close_preview_window)
        self.pv_zoom = 1.0; self.pv_pan = [0, 0]
        self._update_preview()

    # ---- pop-out preview: background + zoom/pan ----
    def _set_pv_bg(self, mode):
        self.pv_bg = mode
        if hasattr(self, "_pv_bg_btns"):
            for m, btn in self._pv_bg_btns.items():
                btn.config(relief=(tk.SUNKEN if m == mode else tk.RAISED))
        self._update_preview()

    def _pv_set_zoom(self, z, anchor=None):
        if self.pv_canvas is None:
            return
        z = max(0.1, min(32.0, z))
        cw = max(self.pv_canvas.winfo_width(), 10)
        ch = max(self.pv_canvas.winfo_height(), 10)
        if anchor is not None:
            ax, ay = anchor
            # keep the point under the cursor fixed
            cx = cw / 2 + self.pv_pan[0]
            cy = ch / 2 + self.pv_pan[1]
            k = z / self.pv_zoom if self.pv_zoom else 1
            self.pv_pan[0] = (cx - ax) * k + ax - cw / 2
            self.pv_pan[1] = (cy - ay) * k + ay - ch / 2
        self.pv_zoom = z
        self._update_preview()

    def _pv_reset_view(self):
        self.pv_zoom = 1.0; self.pv_pan = [0, 0]
        self._update_preview()

    def _pv_on_wheel(self, evt):
        if getattr(evt, "num", None) == 4:
            step = 1
        elif getattr(evt, "num", None) == 5:
            step = -1
        else:
            step = 1 if evt.delta > 0 else -1
        self._pv_set_zoom(self.pv_zoom * (1.15 ** step), anchor=(evt.x, evt.y))
        return "break"

    def _pv_pan_start(self, evt):
        self._pv_pan_drag = (evt.x, evt.y, list(self.pv_pan))
        self.pv_canvas.config(cursor="fleur")

    def _pv_pan_move(self, evt):
        if self._pv_pan_drag is None:
            return
        sx, sy, pan0 = self._pv_pan_drag
        self.pv_pan[0] = pan0[0] + (evt.x - sx)
        self.pv_pan[1] = pan0[1] + (evt.y - sy)
        self._update_preview()

    def _pv_pan_end(self, _evt):
        self._pv_pan_drag = None
        self.pv_canvas.config(cursor="")

    def _close_preview_window(self):
        if self.pv_win is not None:
            self.pv_win.destroy()
        self.pv_win = self.pv_canvas = self.pv_img = None
        self.pv_zoom_lbl = None

    @staticmethod
    def _checkerboard(h, w, cell=12):
        board = np.zeros((h, w, 3), np.uint8)
        light, dark = 200, 160
        yy, xx = np.mgrid[0:h, 0:w]
        mask = ((yy // cell) + (xx // cell)) % 2 == 0
        board[mask] = light
        board[~mask] = dark
        return board

    # =========================================================== view: zoom/pan
    def _clamp_zoom(self, z):
        return max(self._min_zoom, min(self._max_zoom, z))

    def _set_zoom(self, z, anchor=None):
        """Set zoom to ``z``. If ``anchor`` (canvas px) is given, keep the image
        point under it fixed (zoom toward the cursor); else keep canvas center."""
        if self.st.image_bgr is None:
            return
        z = self._clamp_zoom(z)
        if abs(z - self.zoom) < 1e-6:
            return
        h, w = self.st.image_bgr.shape[:2]
        cw = max(self.canvas.winfo_width(), 10)
        ch = max(self.canvas.winfo_height(), 10)
        if anchor is None:
            anchor = (cw / 2, ch / 2)
        ax, ay = anchor
        # Image coord currently under the anchor (using the present transform).
        ox, oy = self.off
        img_x = (ax - ox) / self.scale if self.scale else 0
        img_y = (ay - oy) / self.scale if self.scale else 0
        # New scale, then solve pan so that img point maps back under the anchor.
        fit = self._fit_scale(w, h)
        new_scale = fit * z
        nw, nh = w * new_scale, h * new_scale
        base_ox = (cw - nw) / 2
        base_oy = (ch - nh) / 2
        # want: base_ox + pan_x + img_x*new_scale == ax
        self.pan[0] = ax - img_x * new_scale - base_ox
        self.pan[1] = ay - img_y * new_scale - base_oy
        self.zoom = z
        self._clamp_pan()
        self.refresh()

    def _clamp_pan(self):
        """Keep at least part of the image on-screen so it can't be lost."""
        if self.st.image_bgr is None:
            return
        h, w = self.st.image_bgr.shape[:2]
        cw = max(self.canvas.winfo_width(), 10)
        ch = max(self.canvas.winfo_height(), 10)
        fit = self._fit_scale(w, h)
        scale = fit * self.zoom
        nw, nh = w * scale, h * scale
        base_ox = (cw - nw) / 2
        base_oy = (ch - nh) / 2
        margin = 40  # keep this many px of image reachable at the edges
        # allowed range for off = base + pan so image stays partly visible
        min_ox, max_ox = margin - nw, cw - margin
        min_oy, max_oy = margin - nh, ch - margin
        ox = base_ox + self.pan[0]
        oy = base_oy + self.pan[1]
        ox = max(min_ox, min(max_ox, ox))
        oy = max(min_oy, min(max_oy, oy))
        self.pan[0] = ox - base_ox
        self.pan[1] = oy - base_oy

    def _on_wheel(self, evt):
        if self.st.image_bgr is None:
            return
        # Normalize direction across platforms.
        if getattr(evt, "num", None) == 4:
            step = 1
        elif getattr(evt, "num", None) == 5:
            step = -1
        else:
            step = 1 if evt.delta > 0 else -1
        factor = 1.15 ** step
        self._set_zoom(self.zoom * factor, anchor=(evt.x, evt.y))
        return "break"

    def reset_view(self):
        self.zoom = 1.0
        self.pan = [0, 0]
        self.refresh()

    # ---- panning (middle-drag or space+left-drag) ----
    def _pan_cursor(self, on):
        if on:
            self.canvas.config(cursor="fleur")
        else:
            self.canvas.config(cursor="crosshair")

    def _on_pan_start(self, evt):
        if self.st.image_bgr is None:
            return
        self._pan_drag = (evt.x, evt.y, list(self.pan))
        self._pan_cursor(True)
        return "break"

    def _on_pan_move(self, evt):
        if self._pan_drag is None:
            return
        sx, sy, pan0 = self._pan_drag
        self.pan[0] = pan0[0] + (evt.x - sx)
        self.pan[1] = pan0[1] + (evt.y - sy)
        self._clamp_pan()
        self.refresh()
        return "break"

    def _on_pan_end(self, _evt):
        self._pan_drag = None
        self._pan_cursor(self._space_pan)
        return "break"

    def _on_space_down(self, _evt):
        # Ignore if typing in an entry.
        w = self.root.focus_get()
        if isinstance(w, (tk.Entry, ttk.Entry)):
            return
        if not self._space_pan:
            self._space_pan = True
            self._pan_cursor(True)
        return "break"

    def _on_space_up(self, _evt):
        self._space_pan = False
        if self._pan_drag is None:
            self._pan_cursor(False)

    # =========================================================== view: overlays
    def _create_nav_overlay(self):
        """Top-right zoom slider + navigator minimap (child widgets of canvas)."""
        panel = tk.Frame(self.canvas, bg="#2b2b2b", bd=1, relief=tk.RIDGE)
        # Zoom controls row.
        row = tk.Frame(panel, bg="#2b2b2b")
        row.pack(side=tk.TOP, fill=tk.X, padx=4, pady=(4, 0))
        tk.Button(row, text="−", width=2, command=lambda: self._set_zoom(self.zoom / 1.25),
                  bg="#3b3b3b", fg="#eee", bd=0, activebackground="#4a4a4a").pack(side=tk.LEFT)
        self.zoom_var = tk.DoubleVar(value=1.0)
        self.zoom_slider = ttk.Scale(row, from_=self._min_zoom, to=self._max_zoom,
                                     orient=tk.HORIZONTAL, length=120,
                                     variable=self.zoom_var, command=self._on_slider)
        self.zoom_slider.pack(side=tk.LEFT, padx=4)
        tk.Button(row, text="+", width=2, command=lambda: self._set_zoom(self.zoom * 1.25),
                  bg="#3b3b3b", fg="#eee", bd=0, activebackground="#4a4a4a").pack(side=tk.LEFT)
        self.zoom_pct = tk.Label(row, text="100%", width=6, bg="#2b2b2b", fg="#ddd",
                                 anchor=tk.E)
        self.zoom_pct.pack(side=tk.LEFT)
        tk.Button(row, text="Fit", width=3, command=self.reset_view,
                  bg="#3b3b3b", fg="#eee", bd=0, activebackground="#4a4a4a").pack(side=tk.LEFT, padx=(4, 0))
        # Navigator minimap.
        self.nav_canvas = tk.Canvas(panel, width=180, height=140, bg="#1c1c1c",
                                    highlightthickness=0, cursor="hand2")
        self.nav_canvas.pack(side=tk.TOP, padx=4, pady=4)
        self.nav_canvas.bind("<Button-1>", self._on_nav_click)
        self.nav_canvas.bind("<B1-Motion>", self._on_nav_click)
        self.nav_canvas.bind("<ButtonRelease-1>", lambda _e: setattr(self, "_nav_drag", False))
        self.nav_panel = panel
        self.nav_window = self.canvas.create_window(
            0, 0, anchor=tk.NE, window=self.nav_panel, tags=("nav_overlay",)
        )
        self._place_nav_overlay()

    def _place_nav_overlay(self):
        if self.nav_window is None:
            return
        cw = max(self.canvas.winfo_width(), 10)
        self.canvas.coords(self.nav_window, cw - 8, 8)
        self.canvas.tag_raise(self.nav_window)

    def _nav_dims(self):
        """Minimap draw rect: full image fit inside the nav canvas, letterboxed."""
        if self.st.image_bgr is None:
            return None
        h, w = self.st.image_bgr.shape[:2]
        nvw = max(self.nav_canvas.winfo_width(), 180)
        nvh = max(self.nav_canvas.winfo_height(), 140)
        s = min(nvw / w, nvh / h)
        dw, dh = int(w * s), int(h * s)
        dx, dy = (nvw - dw) // 2, (nvh - dh) // 2
        return s, dx, dy, dw, dh

    def _update_nav(self):
        if self.nav_canvas is None or self.st.image_bgr is None:
            return
        dims = self._nav_dims()
        if dims is None:
            return
        s, dx, dy, dw, dh = dims
        thumb = cv2.resize(self.st.image_bgr, (max(1, dw), max(1, dh)))
        rgb = cv2.cvtColor(thumb, cv2.COLOR_BGR2RGB)
        self.nav_img = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.nav_canvas.delete("all")
        self.nav_canvas.create_image(dx, dy, anchor=tk.NW, image=self.nav_img)
        # Viewport rectangle = which part of the image the main canvas shows.
        cw = max(self.canvas.winfo_width(), 10)
        ch = max(self.canvas.winfo_height(), 10)
        ox, oy = self.off
        # image-space visible window (px), clamped to image bounds
        h, w = self.st.image_bgr.shape[:2]
        vx0 = max(0, (0 - ox) / self.scale)
        vy0 = max(0, (0 - oy) / self.scale)
        vx1 = min(w, (cw - ox) / self.scale)
        vy1 = min(h, (ch - oy) / self.scale)
        rx0, ry0 = dx + vx0 * s, dy + vy0 * s
        rx1, ry1 = dx + vx1 * s, dy + vy1 * s
        self.nav_canvas.create_rectangle(rx0, ry0, rx1, ry1,
                                         outline="#ffcc00", width=2)

    def _on_nav_click(self, evt):
        """Click/drag on the minimap re-centers the main view there."""
        if self.st.image_bgr is None:
            return
        self._nav_drag = True
        dims = self._nav_dims()
        if dims is None:
            return
        s, dx, dy, dw, dh = dims
        h, w = self.st.image_bgr.shape[:2]
        img_x = (evt.x - dx) / s
        img_y = (evt.y - dy) / s
        img_x = max(0, min(w, img_x))
        img_y = max(0, min(h, img_y))
        # Center the main canvas on (img_x, img_y).
        cw = max(self.canvas.winfo_width(), 10)
        ch = max(self.canvas.winfo_height(), 10)
        fit = self._fit_scale(w, h)
        scale = fit * self.zoom
        base_ox = (cw - w * scale) / 2
        base_oy = (ch - h * scale) / 2
        # want: base_ox + pan_x + img_x*scale == cw/2
        self.pan[0] = cw / 2 - img_x * scale - base_ox
        self.pan[1] = ch / 2 - img_y * scale - base_oy
        self._clamp_pan()
        self.refresh()

    def _on_slider(self, _val):
        if self.zoom_var is None:
            return
        self._set_zoom(float(self.zoom_var.get()))

    def _sync_zoom_slider(self):
        if self.zoom_var is None:
            return
        # Update without retriggering the command callback.
        self.zoom_slider.configure(command="")
        self.zoom_var.set(self.zoom)
        self.zoom_slider.configure(command=self._on_slider)
        if hasattr(self, "zoom_pct"):
            self.zoom_pct.config(text=f"{int(round(self.zoom * 100))}%")

    def _fit_scale(self, w, h):
        """The image->canvas scale that fits the whole image (zoom == 1.0)."""
        cw = max(self.canvas.winfo_width(), 10)
        ch = max(self.canvas.winfo_height(), 10)
        return min(cw / w, ch / h)

    def _show(self, bgr):
        cw = max(self.canvas.winfo_width(), 10)
        ch = max(self.canvas.winfo_height(), 10)
        h, w = bgr.shape[:2]
        fit = self._fit_scale(w, h)
        self.scale = fit * self.zoom
        nw, nh = max(1, int(round(w * self.scale))), max(1, int(round(h * self.scale)))
        # Centered layout plus the user's pan offset.
        ox = (cw - nw) // 2 + int(self.pan[0])
        oy = (ch - nh) // 2 + int(self.pan[1])
        self.off = (ox, oy)
        rgb = cv2.cvtColor(cv2.resize(bgr, (nw, nh)), cv2.COLOR_BGR2RGB)
        self.disp_img = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.canvas.delete("main_image")
        self.canvas.create_image(ox, oy, anchor=tk.NW,
                                 image=self.disp_img, tags=("main_image",))
        self._place_embedded_preview()
        self._place_nav_overlay()
        self._update_nav()
        self._sync_zoom_slider()

    # --------------------------------------------------------------- saving
    def save_cutout(self):
        """Save a TIGHT-CROPPED PNG of the selected part (else character) — the
        image to open/drag into paint apps. Uses the same flatten+crop as the
        drag-out so it isn't a full-canvas mostly-transparent image."""
        from .spinetree_export import (_flatten_composite_bgra, _alpha_bbox)
        node = (self.cut_panel.sel_part
                if self.mode.get() in ("cut", "brush") and self.cut_panel.sel_part is not None
                else self.sel)
        if node is None:
            messagebox.showinfo("Save", "Pick a character or part first.")
            return
        name = getattr(node, "name", "") or (
            (self.sel.gender if self.sel and self.sel.gender != "?" else "char")
            + f"_{getattr(self.sel, 'index', 0)}")
        path = filedialog.asksaveasfilename(
            defaultextension=".png", initialfile=f"{name}.png",
            filetypes=[("PNG", "*.png")])
        if not path:
            return
        bgra = _flatten_composite_bgra(self.st, node, soft=True)
        if bgra is None:
            messagebox.showinfo("Save", "Nothing to save (empty cutout).")
            return
        bbox = _alpha_bbox(bgra)
        if bbox is not None:
            x0, y0, x1, y1 = bbox
            bgra = bgra[y0:y1, x0:x1]                 # tight crop
        cv2.imwrite(path, bgra)
        self.set_status(f"Saved cropped cutout: {path}")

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
    from .spinetree_drag import make_dnd_root
    root = make_dnd_root("1180x780")
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
