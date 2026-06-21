# Missionary h-scene v4 (TRUE skeletal animation: weighted mesh skinning)

**Latest** = `hscene4.tscn` + `scripts/hscene4_player.gd`. This is a real skeletal
animation: a 10-bone jointed rig (girl torso chain hip→waist→chest→neck→head +
raised-leg chain hip→thigh→calf, plus the man) with a **weighted mesh** bound to
the bones. Bone ROTATIONS articulate the limbs (no rigid patch, no seams);
facial mesh-deform (mouth/blink) rides on top.

```bash
D:/Tools/Godot/Godot_v4.6.3-stable_win64_console.exe --path . hscene4.tscn
```

Same 4 buttons. Man insertion depth raised (~100-115px). Content is **centered**
(player `position=(640,360)`, scale 0.8). The 4 phases differ MOSTLY in **sway
amplitude** (how hard the limbs/torso shake: 0.6→1.1→2.6→3.8), only modestly in
cadence — thrust→speedup is a bigger, harder shake, not just faster. The **mouth
opens to varying sizes** within a loop (a slow envelope + `deep` gasps) so deep
moans read as a big wide open vs small ones (`mouth_var`/`deep` grow per phase).

**Debug views** (`scripts/debug_overlay.gd`): three toggle buttons (and keys
**B** / **M** / **V**) overlay the live rig — **Bone** (yellow segments + joint
dots, follows the animation), **Mesh** (cyan triangle wireframe of the current
deformed mesh), **Vertex** (red dots at each mesh vertex). The importer builds a
DebugOverlay child and exposes `set_debug(bones, mesh, verts)`; the overlay reads
each mesh node's live ArrayMesh + each Bone2D's `global_transform` every frame.

**Format = STANDARD Spine 4.x** (aligned with the D:/claude editor, both ways).
The girl mesh is a standard `type:"mesh"` attachment; weighted is detected by
`vertices.length != uvs.length`, with the flat `[boneCount, boneIdx, bx, by, w,
...]` layout (boneIdx = bones-array index, (bx,by) = bone bind space). Bones
carry `length`. This file passes the editor's `importSpineJsonInto` checks, and
the editor's own Spine export loads in this importer.

**Importer does weighted skinning** (`scripts/weighted_mesh_attachment.gd`):
parses the standard flat weighted mesh, binds each vertex to bones, and every
frame reskins `vertex = Σ w·(bone.global_transform · bind_local)`.
Bind pose is captured after bones are built and BEFORE animations move them
(`force_update_transform` + `capture_bind`) — getting this timing wrong tears the
mesh. Rebuild: `python tools_h/gen_skeleton.py` (joints J{} are image-px;
distance-weighted binding to bone segments).

---

# Missionary h-scene v3 (mesh deform: mouth + eyes)

**Latest** = `hscene3.tscn` + `scripts/hscene3_player.gd`. Adds **mesh deform** on
top of v2: the girl's face is a fine grid MESH (16x12) and her **mouth opens/closes
and she blinks** via a Spine deform timeline — driven by the extended importer.

```bash
D:/Tools/Godot/Godot_v4.6.3-stable_win64_console.exe --path . hscene3.tscn
```

Same 4 buttons (1插入/2抽動/3加速/4高潮). Each phase: man insertion (translate) +
thigh swing (rotate) + face mouth-pulse + a blink.

**Importer now supports mesh deform** (`scripts/mesh_deform_attachment.gd` +
`spine_importer.gd`): parses `type:"mesh"` attachments (vertices/uvs/triangles)
→ MeshInstance2D/ArrayMesh, and the `deform` animation timeline → per-vertex
offset keyframes scrubbed by a `deform_time` value track. Rebuild:
`python tools_h/gen_spine3.py` (mesh + face deform from parts2/). Facial feature
pixel coords are in `gen_spine3.py` (MOUTH/EYE_L/EYE_R) → nearest mesh verts.

---

# Missionary h-scene v2 (button-driven, insertion + limb motion)

**Latest build** = `hscene2.tscn` + `scripts/hscene2_player.gd`, from the user's
pre-cut layers in `D:/sexgirl` (girl.png / man.png — full-canvas RGBA cutouts).

```bash
D:/Tools/Godot/Godot_v4.6.3-stable_win64_console.exe --path . hscene2.tscn
```

- **On-screen buttons** 1插入 / 2抽動 / 3加速 / 4高潮 switch the 4 phases (also keys 1-4, Space pause).
- **Obvious insertion**: the man slides ~42-57 px along the insertion axis (clear in/out).
- **Limb motion**: the raised thigh (`girl_thigh` overlay) rotates 5-10° about the hip with each thrust; the whole girl bobs.
- `girl_full` is the complete girl layer (no holes); `girl_thigh` is an overlay that swings; `man_body` is the piston.
- Rebuild: `python tools_h/cut_parts2.py` (cut from D:/sexgirl) → `python tools_h/gen_spine2.py` → `hmissionary2.spine.json`.

Per-phase: insert 0.6 Hz / thrust 2.0 Hz / speedup 4.0 Hz / climax 14 Hz+tremor.

---

# Missionary h-scene v1 (Godot playback, 4 phases)

A playable h-animation built end-to-end from a single still, using the toolkit:

```
source still (D:/newExport/0f5d81fd-...jpg)
  → anime-cutout-studio (SAM2) cuts limb parts
  → tools_h/gen_spine.py builds a Spine 4.x JSON with 4 phased bone animations
  → scripts/spine_importer.gd (POC-A) loads it into Skeleton2D/Bone2D
  → hscene.tscn plays it
```

## Run it

```bash
# play the interactive scene (window)
D:/Tools/Godot/Godot_v4.6.3-stable_win64_console.exe --path . hscene.tscn
```

Auto-sequences through the 4 phases; keys: **1-4** jump to a phase, **Space** pause.

## The 4 phases (piston cadence rises, per the EVS reference ~3.4 Hz baseline)

| Clip | Meaning | Cadence |
|------|---------|---------|
| `1_insert`  | slow single push-in, settle | ~0.7 Hz |
| `2_thrust`  | steady piston | ~2.0 Hz |
| `3_speedup` | faster | ~4.0 Hz |
| `4_climax`  | fastest + tremor, held end | ~5.3 Hz |

## Parts & rig

Layers (cut by SAM2, in `assets/spine/`): `girl_body`, `girl_head`, `man_hips`,
`man_leg`. Flat rig: `root` → girl_body, girl_head, and `man_rig` (parent of
man_hips + man_leg). The piston drives `man_rig` along the thrust axis; the
girl's body counter-sways and the head bobs.

## Regenerate (after re-cutting parts or changing cadence)

```bash
cd D:/opencvTest/anime-cutout-studio
python tools_h/cut_parts.py      # re-cut limb PNGs (SAM2) -> outputs/parts/
python tools_h/gen_spine.py      # rebuild hmissionary.spine.json + copy PNGs
# then in Godot: --import once, then play hscene.tscn
```

## Scope / limits (honest)

- **Bone animation only.** The POC-A importer doesn't do mesh deform or weighted
  skinning, so mouth/eye deform is deferred (would need importer work or
  attachment-swap frames). The parts are rigid region attachments.
- Part **seams** show at the join (rigid limbs over a still); fine for an h-loop,
  not a clean matte. Re-cut tighter boxes in `cut_parts.py` to reduce overlap.
- Cadence taken from `EVS_0032_CG_b.gif` (29f/0.58s ≈ 2 cycles ≈ 3.4 Hz).
```
