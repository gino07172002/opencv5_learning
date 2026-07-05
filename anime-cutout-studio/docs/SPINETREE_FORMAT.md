# `.spinetree.json` — drag-a-part → bone-tree contract

The transport format used to drag a Studio **Character** or **Part subtree** onto
the D:/claude editor's WebGL canvas and have it materialize as a Spine-like
**bone tree + slots**.

It is produced by [`studio/spinetree_export.py`](../studio/spinetree_export.py)
(triggered by the drag-out in the part tree) and consumed by the editor's canvas
drop handler (`app/io/spinetree-import.js` on the D:/claude side).

## Why a JSON sidecar and not just an image

A tkinter window cannot originate a browser-native drag that carries arbitrary
metadata. What a Chromium canvas *will* reliably receive on `drop` is
`dataTransfer.files`. So the Studio drag writes a self-contained
`*.spinetree.json` to a temp path and hands the browser that **file** via
`tkinterdnd2`'s OLE file-promise. The editor recognizes the extension and, instead
of importing one flat image, walks the tree and builds bones + slots.

Everything the editor needs is inlined (cutout PNGs are base64 data URLs), so the
file is portable and the temp original can be deleted right after the drop.

## Coordinate convention

All positions are in **source-image pixels**, origin top-left, **y-down** — the
same space Studio masks live in. `pivot` is the mask's bbox center. The importer
converts to the editor's world space (y-up) at import time; producers must NOT
pre-flip.

## Schema

```jsonc
{
  "format": "spinetree",
  "version": 1,
  "source": { "width": 1024, "height": 1536 },   // full source-image canvas
  "root": {                                        // one Character OR one Part
    "name": "girl",
    "kind": "character",                           // "character" | "part"
    "pivot": [610, 470],                           // bbox center, image px (y-down)
    "bbox":  [x0, y0, x1, y1],                      // mask bbox, image px
    "z_order": 0,                                   // slot draw order (leaf only, but always present)
    "image": "data:image/png;base64,....",         // TIGHT-CROPPED RGBA cutout (v2), or null for a pure group
    "imageOrigin": [x0, y0],                        // (v2) crop top-left in full-image px; null if no image
    "imageSize":   [w, h],                          // (v2) cropped PNG dimensions; null if no image
    "children": [ /* nested nodes, same shape */ ]
  }
}
```

**version 2** (current): `image` is cropped to its alpha bbox (not the full
canvas), and `imageOrigin`/`imageSize` say where that crop sits in full-image
space. `pivot`/`bbox` stay in full-image coords. Version 1 payloads (full-canvas
`image`, no origin) still import — the importer treats a missing origin as the
whole canvas.

### Node → editor mapping

| JSON node                | Editor result                                             |
|--------------------------|-----------------------------------------------------------|
| every node               | one **bone**; parent = the enclosing node's bone (root bone's parent = -1) |
| bone head                | node `pivot` (in world space)                             |
| bone tail                | first child's `pivot`, else `pivot + (0, -bboxHeight/2)` (a nub) |
| node with `image != null`| one **slot** placed at `imageOrigin` (size `imageSize`), mesh attachment = cutout, bound to the node's bone |
| node with `image == null`| pure group bone, no slot (a Character that is only a container) |
| `z_order`                | relative slot draw order among siblings                  |

### Dragging to other apps

The drag hands the OS **two files**: the `.spinetree.json` above *and* a plain
tight-cropped `.png` of the flattened cutout. The spine2d editor picks the JSON
(→ bone tree); ordinary paint apps (Paint, Krita, …) pick the PNG. Whoever reads
the drop keeps whichever type it understands.

The importer is idempotent per drop: it namespaces all created bone/slot names
under the root node's name (`girl/hair`, `girl/torso/...`) so re-dropping does
not collide with an earlier import.
