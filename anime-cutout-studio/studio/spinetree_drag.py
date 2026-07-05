"""Wire tkinterdnd2 file-promise drag-out for Character / Part nodes.

Dragging a part-tree node (or a character) out of the Studio window writes a
``*.spinetree.json`` (see :mod:`studio.spinetree_export`) and hands the OS drag a
**file** pointing at it. Dropped on the D:/claude editor's WebGL canvas, that
file is recognized and expanded into a bone tree + slots; dropped anywhere else
it's just a portable JSON file.

tkinterdnd2 is optional: if it isn't installed (or the root wasn't created as a
DnD root) drag-out silently no-ops and the rest of the Studio works unchanged.
Install with ``pip install tkinterdnd2``.
"""
from __future__ import annotations

from pathlib import Path

try:                                                   # optional dependency
    from tkinterdnd2 import TkinterDnD, DND_FILES
    _HAVE_DND = True
except Exception:                                      # pragma: no cover - env dependent
    TkinterDnD = None                                  # type: ignore
    DND_FILES = "DND_Files"                             # type: ignore
    _HAVE_DND = False


def make_dnd_root(geometry: str | None = None):
    """Return a Tk root that supports OLE drag sources when tkinterdnd2 is
    present, else a plain ``tk.Tk`` (drag-out disabled). Falls back gracefully so
    a missing package never blocks launch."""
    import tkinter as tk
    if _HAVE_DND:
        try:
            root = TkinterDnD.Tk()
            if geometry:
                root.geometry(geometry)
            return root
        except Exception:
            pass                                       # tkdnd .dll missing → fall through
    root = tk.Tk()
    if geometry:
        root.geometry(geometry)
    return root


def dnd_available(widget) -> bool:
    """True if this widget can act as a tkinterdnd2 drag source."""
    return _HAVE_DND and hasattr(widget, "drag_source_register")


def register_node_drag_source(widget, resolve_node, build_file):
    """Make ``widget`` a drag source that emits the dragged node's file(s).

    ``resolve_node()``  → the Character/Part currently under selection (or None).
    ``build_file(node)`` → a path, or a **list of paths**, to drag. When several
       are returned they're offered together so the drop target picks what it
       understands: the spine2d editor reads the ``.spinetree.json``; a paint app
       reads the ``.png``.

    Files are produced lazily at drag-init so they reflect the live mask state.
    """
    if not dnd_available(widget):
        return False

    state = {"paths": []}

    def _init(event=None):
        node = resolve_node()
        if node is None:
            return None                                # nothing selected → no drag
        try:
            built = build_file(node)
        except Exception:
            return None
        if built is None:
            return None
        paths = [str(p) for p in (built if isinstance(built, (list, tuple)) else [built])]
        if not paths:
            return None
        state["paths"] = paths
        # tkinterdnd2 wants (actions, types, data). Offer all files; the target
        # keeps whichever type(s) it accepts.
        return (("copy",), (DND_FILES,), tuple(paths))

    def _end(event=None):
        # Best-effort cleanup: targets copy the bytes at drop time, so the temp
        # files can go once the drag ends.
        for p in state.get("paths", []):
            try:
                Path(p).unlink(missing_ok=True)
            except Exception:
                pass
        state["paths"] = []

    try:
        widget.drag_source_register(1, DND_FILES)      # button 1 initiates
        widget.dnd_bind("<<DragInitCmd>>", _init)
        widget.dnd_bind("<<DragEndCmd>>", _end)
    except Exception:
        return False
    return True
