"""CutPanel — the single place all cutting / layering lives.

One component that, for the character selected in the main list, lets you carve
its part *tree* (arbitrary depth, containment-clipped) by three interchangeable
methods that share a **Target** and a **Name**:

* **Cut by text**  — type a CLIPSeg search cue in *Text*; the matched region is
  cut and named after *Name* (or the search text if Name is blank).
* **+ Box**        — draw a box on the canvas; the cut is named after *Name*.
* **Auto set**     — batch-cut the built-in default part list (ignores Name/Text).

plus **New character by text** (search the whole image and carve a top-level
character/object — the only text action that does not require a selected target).

Target = the selected character, narrowed to a selected tree node if one is
picked; new cuts nest under that node, else under the character (root level).

The panel drives the App through a small contract: ``app.sel`` (selected
Character), ``app.st`` (Studio), ``app._run_bg`` / ``app.set_status`` /
``app.refresh`` / ``app.busy``, and ``app.begin_box(on_done)`` to start a
canvas rubber-band whose result (image-space box) comes back to ``on_done``.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from studio.backend import DEFAULT_PARTS, Part


class CutPanel:
    def __init__(self, parent: tk.Widget, app):
        self.app = app
        self.sel_part: Part | None = None
        self._tree_items: dict[str, Part] = {}
        self._log_lines: list[str] = []
        self._hide_after = None

        self.frame = ttk.Frame(parent)
        self._build(self.frame)

    # ----------------------------------------------------------------- build
    def _build(self, f: ttk.Frame):
        ttk.Separator(f, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=4)
        ttk.Label(f, text="Cut / Split", font=("", 9, "bold")).pack(anchor=tk.W)

        self.target_lbl = ttk.Label(f, text="Target: (pick a character)",
                                    foreground="#357")
        self.target_lbl.pack(anchor=tk.W, pady=(2, 4))

        # Solid fill: close enclosed interior holes so a cut part isn't see-through
        # where a logo/highlight fooled the matte. On by default; off keeps the
        # raw soft alpha (e.g. genuinely translucent hair strands). Placed up top
        # so it's always visible even when the panel is tall.
        self.solid_var = tk.BooleanVar(value=bool(getattr(self.app.st, "solid_fill", True)))
        ttk.Checkbutton(f, text="Solid fill (close interior holes)",
                        variable=self.solid_var,
                        command=self._on_solid_toggle).pack(anchor=tk.W, pady=(0, 4))

        # Layer name (the cut part's tree node + PSD layer label) — free text,
        # default parts only as suggestions. Distinct from a character's Subject.
        name_row = ttk.Frame(f); name_row.pack(fill=tk.X)
        ttk.Label(name_row, text="Layer name").pack(side=tk.LEFT)
        self.name_var = tk.StringVar()
        self.name_box = ttk.Combobox(name_row, textvariable=self.name_var,
                                     values=DEFAULT_PARTS, width=13)
        self.name_box.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0))

        # Text (CLIPSeg search cue) + its cut button.
        text_row = ttk.Frame(f); text_row.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(text_row, text="Text", width=10).pack(side=tk.LEFT)
        self.text_var = tk.StringVar()
        self.text_entry = ttk.Entry(text_row, textvariable=self.text_var, width=13)
        self.text_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0))
        self.text_entry.bind("<Return>", lambda e: self.cut_by_text())

        btns = ttk.Frame(f); btns.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(btns, text="Cut by text",
                   command=self.cut_by_text).pack(side=tk.LEFT)
        self.box_btn = ttk.Button(btns, text="+ Box", command=self.toggle_box)
        self.box_btn.pack(side=tk.LEFT, padx=4)
        ttk.Button(btns, text="Auto set", command=self.auto_set).pack(side=tk.LEFT)

        # Whole-image CLIPSeg route.  This is deliberately separate from
        # "Cut by text": it ignores Target/Layer name and adds a top-level item
        # to Characters, named after the Text cue.  It also works when the
        # Characters list is empty.
        ttk.Button(f, text="New character from text",
                   command=self.new_character_by_text).pack(fill=tk.X, pady=(4, 0))

        # progress (indeterminate) + last few log lines, hidden until a cut runs
        self.progress = ttk.Progressbar(f, mode="indeterminate")
        self.log = ttk.Label(f, text="", justify=tk.LEFT, wraplength=190,
                             foreground="#555", font=("", 8))

        ttk.Label(f, text="Parts (tree)").pack(anchor=tk.W, pady=(6, 0))
        self.tree = ttk.Treeview(f, height=8, show="tree", selectmode="browse")
        self.tree.pack(fill=tk.X)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        # Drag a tree node out → a .spinetree.json the editor turns into bones+slots.
        self.app._register_spinetree_drag(self.tree, self._drag_node)
        trow = ttk.Frame(f); trow.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(trow, text="Remove", command=self.remove_selected).pack(side=tk.LEFT)
        self.del_point_btn = ttk.Button(trow, text="Delete point",
                                        command=self.toggle_delete_point)
        self.del_point_btn.pack(side=tk.LEFT, padx=4)

        ttk.Label(f, wraplength=200, foreground="#777", font=("", 8),
                  text="Layer name = the part's tree/PSD label · Text = what to "
                       "search for. Select a tree node to nest the next cut under "
                       "it; else it goes under the character. New character by "
                       "text searches the whole image and uses Text as its name. "
                       "L/R-click refines the selected node (or character)."
                  ).pack(anchor=tk.W, pady=4)

    # ---------------------------------------------------------- visibility
    def show(self):
        self.frame.pack(anchor=tk.W, fill=tk.X, pady=(4, 0))
        self.fill_tree()

    def hide(self):
        self.frame.pack_forget()

    # ----------------------------------------------------------- the target
    @property
    def parent_part(self) -> Part | None:
        """Tree node the next cut nests under (None = character root level)."""
        return self.sel_part

    def _target_text(self) -> str:
        ch = self.app.sel
        if ch is None:
            return "(pick a character)"
        base = ch.name or f"#{ch.index}"
        return f"{base} ▸ {self.sel_part.name}" if self.sel_part else base

    def _refresh_target_label(self):
        self.target_lbl.config(text=f"Target: {self._target_text()}")

    # ------------------------------------------------------------- the tree
    def fill_tree(self):
        self.tree.delete(*self.tree.get_children())
        self._tree_items.clear()
        self._refresh_target_label()
        ch = self.app.sel
        if ch is None:
            return

        def insert(node: Part, parent_iid: str):
            iid = self.tree.insert(parent_iid, tk.END, text=node.label(), open=True)
            self._tree_items[iid] = node
            for child in sorted(node.children, key=lambda p: p.z_order):
                insert(child, iid)

        for root in sorted(self.app.st.parts.get(ch.index, []),
                           key=lambda p: p.z_order):
            insert(root, "")
        if self.sel_part is not None:
            for iid, part in self._tree_items.items():
                if part is self.sel_part:
                    self.tree.selection_set(iid)
                    break

    def _on_solid_toggle(self):
        self.app.st.solid_fill = bool(self.solid_var.get())
        # Preview (embedded/pop-out) reads cutouts, so refresh to show the effect.
        self.app._update_preview()

    def _drag_node(self):
        """Node to drag out: the highlighted tree Part, else the whole character
        (so dragging with nothing selected still exports the character subtree)."""
        return self.sel_part if self.sel_part is not None else self.app.sel

    def _on_tree_select(self, _evt):
        sel = self.tree.selection()
        self.sel_part = self._tree_items.get(sel[0]) if sel else None
        self._refresh_target_label()
        self.app.refresh()

    def on_character_changed(self):
        """Called by App when the selected character changes."""
        self.sel_part = None
        self.fill_tree()

    # ------------------------------------------------- point-edit routing
    def resegment_target(self):
        """(target, reseg_fn) for canvas clicks: selected part else character."""
        if self.sel_part is not None:
            part = self.sel_part
            return part, (lambda: self.app.st.resegment_part(part))
        ch = self.app.sel
        return ch, (lambda: self.app.st.resegment(ch))

    def toggle_delete_point(self):
        self.app.toggle_delete_point()       # App owns delete_point_mode + cursor
        self.del_point_btn.config(
            text="Deleting… click point" if self.app.delete_point_mode
            else "Delete point")

    # ------------------------------------------------------------ the cuts
    def _guard(self) -> bool:
        if self.app.st.image_bgr is None:
            self.app.set_status("Open an image first.")
            return False
        if self.app.busy:
            self.app.set_status("Busy… wait for the current task to finish.")
            return False
        return True

    def cut_by_text(self):
        if not self._guard():
            return
        if self.app.sel is None:
            messagebox.showinfo("Cut", "Pick a character first.")
            return
        text = self.text_var.get().strip()
        if not text:
            self.app.set_status('Type a search cue in "Text", e.g. "hair".')
            return
        name = self.name_var.get().strip() or text
        ch, parent = self.app.sel, self.parent_part
        where = f"under '{parent.name}'" if parent else (ch.name or f"#{ch.index}")
        self.app.set_status(f'Cutting "{text}" as "{name}" {where}…')
        self._start_progress(f'{name} ⟵ "{text}" ({where})')
        self.app._run_bg(
            lambda: self.app.st.cut_part_by_prompt(
                ch, text, name=name, parent_part=parent,
                progress=self._queue_log),
            lambda part: self._after_cut_part(part),
            lambda err: self._finish_progress(f'Could not cut "{text}": {err}'),
        )

    def new_character_by_text(self):
        """Use whole-image CLIPSeg + SAM2 to add a top-level Character/object."""
        if not self._guard():
            return
        text = self.text_var.get().strip()
        if not text:
            self.app.set_status('Type a whole-image search cue in "Text", '
                                'e.g. "a sword".')
            return
        self.app.set_status(f'Searching the whole image for "{text}"…')
        self._start_progress(f'new character ⟵ "{text}" (whole image)')
        self.app._run_bg(
            lambda: self.app.st.cut_by_prompt(text, progress=self._queue_log),
            lambda ch: self._after_new_character(ch, text),
            lambda err: self._finish_progress(
                f'Could not create character from "{text}": {err}'),
        )

    def auto_set(self):
        if not self._guard():
            return
        if self.app.sel is None:
            messagebox.showinfo("Cut", "Pick a character first.")
            return
        ch, parent = self.app.sel, self.parent_part
        where = f"under '{parent.name}'" if parent else f"#{ch.index}"
        self.app.set_status(f"Auto set {where} (default part list)…")
        self._start_progress(f"auto set {where}")
        self.app._run_bg(
            lambda: self.app.st.auto_parts(ch, parent_part=parent,
                                           progress=self._queue_log),
            lambda made: self._after_auto(made),
            lambda err: self._finish_progress(f"Auto set failed: {err}"),
        )

    def toggle_box(self):
        """Draw a box on the canvas, then cut a part from it named after Name."""
        if self.app.sel is None:
            messagebox.showinfo("Cut", "Pick a character first.")
            return
        if self.app.box_active:
            self.app.cancel_box()
            self.box_btn.config(text="+ Box")
            return
        name = self.name_var.get().strip() or "part"
        parent = self.parent_part
        self.box_btn.config(text="✓ Drawing… ")
        tgt = f"under '{parent.name}'" if parent else "the character"
        self.app.set_status(f"Drag a box for part '{name}' ({tgt}).")
        self.app.begin_box(self._on_box_done)

    def _on_box_done(self, box):
        self.box_btn.config(text="+ Box")
        if box is None or self.app.sel is None:
            return
        name = self.name_var.get().strip() or "part"
        ch, parent = self.app.sel, self.parent_part
        self.app.set_status(f"Cutting part '{name}' with SAM2…")
        self.app._run_bg(
            lambda: self.app.st.add_part_from_box(ch, name, box, parent_part=parent),
            lambda part: self._after_cut_part(part),
        )

    # -------------------------------------------------------- cut callbacks
    def _after_cut_part(self, part):
        self.sel_part = part
        self.fill_tree()
        self._finish_progress(f'Cut "{part.name}".')
        self.app.set_status(f'Cut "{part.name}". Click to refine, or select it and '
                            'cut again to split it further.')
        self.app.refresh()

    def _after_new_character(self, ch, text: str):
        # The prompt is the most useful initial Subject; users can rename it in
        # the Characters header without conflating it with a part's Layer name.
        ch.name = text
        self.sel_part = None
        self.app._fill_list(self.app.st.characters)
        self.app.select_character(ch)
        self._finish_progress(f'Created character/object "{text}".')
        self.app.set_status(f'Created "{text}" from the whole image. Left/right-'
                            'click to refine it, or edit Subject to rename it.')
        self.app.refresh()

    def _after_auto(self, made):
        self.fill_tree()
        self._finish_progress(f"Auto set: cut {len(made)} part(s).")
        self.app.set_status(f"Cut {len(made)} part(s). Select one and cut again to "
                            "split it further, or click to refine.")
        self.app.refresh()

    def remove_selected(self):
        if self.sel_part is not None:
            self.app.st.remove_part(self.sel_part)
            self.sel_part = None
            self.fill_tree()
            self.app.set_status("Removed part.")
        elif self.app.sel is not None:
            self.app.st.remove_character(self.app.sel)
            self.app.sel = None
            self.app._fill_list(self.app.st.characters)
            self.fill_tree()
            self.app.set_status("Removed character.")
        self.app.refresh()

    # ------------------------------------------------- progress (inline)
    def _start_progress(self, header: str):
        if self._hide_after is not None:
            self.app.root.after_cancel(self._hide_after)
            self._hide_after = None
        self._log_lines = [header]
        self.log.config(text="\n".join(self._log_lines))
        self.progress.pack(fill=tk.X, pady=(4, 0))
        self.log.pack(fill=tk.X)
        self.progress.start(12)

    def _queue_log(self, message: str):
        self.app.root.after(0, lambda: self._append_log(message))

    def _append_log(self, message: str):
        self._log_lines.append(message)
        self._log_lines = self._log_lines[-4:]
        self.log.config(text="\n".join(self._log_lines))
        self.app.set_status(message)

    def _finish_progress(self, message: str):
        self._append_log(message)
        self.progress.stop()
        self._hide_after = self.app.root.after(4000, self._hide_progress)

    def _hide_progress(self):
        self.progress.stop()
        self.progress.pack_forget()
        self.log.pack_forget()
        self._hide_after = None
