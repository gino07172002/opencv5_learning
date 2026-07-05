# Weighted-mesh deformation: failure summary for review

## Goal
Make the **girl** in the poolside H-scene deform as a single skinned image: one
full-body PNG → triangulated mesh → bound to a small bone skeleton
(hip/torso/head/arms/legs) with per-vertex weights → bones animate → the one
image bends smoothly (Spine-style weighted mesh / linear-blend skinning). No
image splitting.

This is the ONE original requirement we could not get working. The shipped game
falls back to **rigid region** attachments (girl = one rigid sprite + a male
piston sprite), which animates and renders correctly. Everything else (clicker
interaction, 4 phases, heart progress bar, flashing, G-spot SFX, blush/state,
dialogue, climax gate) is done and visually verified.

## The pipeline (3 tools, 3 coordinate conventions)
1. **d:/claude** — browser Spine-like editor, driven headlessly via an MCP
   server (`D:/claude/mcp-server/animation-editor-mcp.js`, Playwright + a static
   file server). We build the rig with MCP tools: `ai_import_image`,
   `ai_mesh_auto_foreground` + `ai_mesh_apply`, `ai_add_bone`,
   `ai_bind_slot_to_bone`, `ai_auto_weight_mesh` (we added the last one), then
   `ai_export_spine_json`.
2. **Spine JSON** — the interchange format. Has a synthetic root bone
   `__export_root_yup` with `y:1536, scaleY:-1` to convert the editor's canvas
   (Y-down) space into Spine (Y-up).
3. **Godot importer** — `D:/opencvTest/godot-character-demo/scripts/spine_importer.gd`
   builds `Skeleton2D`/`Bone2D` + a weighted mesh node
   (`scripts/weighted_mesh_attachment.gd`). Window-mode render only (per
   `CLAUDE.md`); headless can't screenshot.

## What works
- Region (non-mesh) attachments export, import, and animate correctly. Verified
  by pixel diff + node-position probe: male sprite moves ~66px screen-space
  between rest and thrust frames. `assets/poolside/spine/poolside.spine.json`
  (current, region) renders fine.
- The mesh + weights DO get created in the editor. Editor project JSON for the
  girl slot shows: attachment `type:mesh`, 207 verts, `weights` length 1656
  (=207×8), 267 triangles, `weightMode:weighted`. The image-space
  `meshData.positions` are correct (positions == uv*imageSize exactly).

## Failure 1 — editor Spine export silently downgraded mesh → region
`ai_export_spine_json` emitted the girl as a **region** (width/height only, no
`vertices`). Root cause (FIXED): in `D:/claude/app/io/project-export-spine-json.js`
the export-attachment object built in the `si.attachments.push({...})` loop did
NOT copy `meshData`/`weightMode`, so `canUseMeshAttachment(ae.meshData=undefined)`
returned false. Fix added meshData/weightMode/useWeights/weightBindMode/
influenceBones/puppetWarp to that push. After the fix the export does emit
`type:mesh` with weighted `vertices`. (This fix is verified working — export size
jumped from tiny to 340KB with real vertex data.)

## Failure 2 — the weighted mesh EXPLODES / mis-renders (UNSOLVED)
With a proper weighted-mesh export, in Godot:
- At rest it sometimes renders OK, but moving ANY girl bone scatters the mesh
  into fragments in a corner (pixel-diff after a 40° bone rotation: body
  vanishes, only stray fragments remain).
- A later hand-built attempt (below) rendered fully **blank**.

### Root cause we identified (bone coordinate space), and why fixes failed
The editor stores bones in an **"edit" coordinate space**: a NON-CONNECTED child
bone's `(tx,ty)` is its **world head** (canvas coords), NOT parent-local; a
CONNECTED child stores `tx`=length-along-parent. See
`computeWorldEditNoInheritRotation` vs `computeWorld` in
`D:/claude/app/core/runtime.js`. But the Spine export wrote `bone.x=b.tx,
bone.y=b.ty` as if they were parent-local. So the non-connected children we added
(arms, legs via `ai_add_bone` headX/headY, connected:false) exported to wrong
positions; Spine/Godot then compose parent·local and the bones land at the image
edges (arms→(80,-93), legs→(1288,372) instead of (475,470)/(390,850)/(450,870)).
A skinned mesh bound to bones that are in the wrong place detonates when they
move. Connected bones (torso/head) were fine.

We attempted to fix the bone export two ways, both still wrong in Godot:
- (a) Decompose every bone to parent-local via
  `mul(invert(parentWorld), boneWorld)` + `atan2` rotation. Tangled the Y axis —
  the synthetic `__export_root_yup` (scaleY:-1) got double-counted.
- (b) Minimal: only convert non-connected child `x,y` to parent-local via
  `transformPoint(invert(canvasWorld[parent]), b.tx, b.ty)` using the editor's
  own `computeWorldEditNoInheritRotation`. Round-trip in canvas space PASSED
  (parent.apply(local) == world head), but the exported skeleton STILL placed
  bones wrong when reconstructed with standard Spine composition, because the
  mesh **bind vertices** (bx,by) were computed by the editor against yet another
  internal world basis that we couldn't reproduce from the exported fields.

### Hand-built attempt (bypass the editor export) — also failed
We pulled the **image-space** `meshData.positions/uvs/indices` (known correct),
defined the 6 girl bones ourselves in image space, computed weights by
distance-to-bone-segment, and emitted standard Spine weighted `vertices`
(bone-local = `inv(boneWorldImg)·vertexImg`). Self-consistency round-trip in
image space was **0.003px** (exact). But the resulting `poolside.spine.json`
rendered **blank** in Godot — i.e. our image-space → Spine-Y-up-under-flip-root →
Godot-importer chain has a wrong Y-sign / basis somewhere we never pinned down.

## A concrete code smell to check on the Godot side
`scripts/spine_importer.gd::_build_weighted_mesh_node` decodes Spine weighted
`vertices` and builds `binds = [bone, weight, Vector2(bx, -by)]`, with a comment
saying these are already bone-local ("pre_bound … no capture pass"). But it calls
`node.setup(uvs, idx, binds, tex, skeleton)` WITHOUT a `pre_bound=true` arg. In
`scripts/weighted_mesh_attachment.gd`, `setup(...)` defaults `pre_bound=false`,
so `capture_bind()` then treats `b[2]` as a **skeleton-local rest_world** and
re-converts it via `bone.global_transform.affine_inverse() * (skel_g *
rest_world)`. So the bone-local bind coords are being run through a rest_world→
bone-local conversion a SECOND time. This double transform is a prime suspect for
both the explosion (Failure 2a) and the blank (hand-built). Likely fixes to try:
1. Pass `pre_bound=true` from `_build_weighted_mesh_node` so the standard Spine
   bone-local binds are used directly (no `capture_bind` re-conversion); OR
2. If keeping the rest_world path, pass `Vector2(bx,-by)` already transformed to
   skeleton-local (i.e. multiply by each bone's rest global) so capture_bind's
   inverse is correct.

## What a reviewer should verify
- Whether the Godot importer's `pre_bound` flag is the actual bug (try #1 above
  with the CURRENT region-era export pipeline re-enabled for mesh), independent of
  the editor bone-coordinate issue.
- Whether, with bones authored as ALL-connected (avoiding the non-connected
  world-coord storage), the editor export + Godot import produce a correct skinned
  mesh — that would isolate the editor bone-export bug from the importer bind bug.
- The correct Y handling across: editor canvas Y-down → `__export_root_yup`
  scaleY:-1 → Godot Bone2D (Y-down) and the weighted_mesh `bx,-by` flip.

## Key files
- Editor export: `D:/claude/app/io/project-export-spine-json.js` (bone map ~L121;
  `canUseMeshAttachment`; `buildMeshAttachment` ~L356).
- Editor bone world math: `D:/claude/app/core/runtime.js`
  (`computeWorld`, `computeWorldEditNoInheritRotation`, `matFromBone`, `invert`,
  `transformPoint`).
- Godot import: `D:/opencvTest/godot-character-demo/scripts/spine_importer.gd`
  (`_build_weighted_mesh_node` ~L260) and
  `scripts/weighted_mesh_attachment.gd` (`setup`/`capture_bind`/`_rebuild`).
- Working region rig: `assets/poolside/spine/poolside.spine.json`.
- Broken mesh export kept for reference: `assets/poolside/spine/poolside_mesh.spine.json`.
- Mesh image-space source data is reproducible via the MCP rig-build recipe in the
  agent memory (import → auto_foreground 14x22 → 6 bones → auto_weight → export).
