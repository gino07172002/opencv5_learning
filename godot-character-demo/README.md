# Skeletal Character Demo

Godot 4.6 demo built from the supplied standing illustration. The character is
split into 21 cropped transparent parts driven by a native `Skeleton2D`.
Arms, hands, legs, feet, torso, pelvis, head, hair, ribbons, and sword are
independent rigid sprites rather than one deforming full-body mesh.

## Run

```powershell
godot --path d:\opencvTest\godot-character-demo
```

## Controls

- `A` / `D` or left / right arrows: move and walk
- `Shift`: run while moving
- `Space`: sword attack
- `K`: kneeling pose
- `F`: defeat pose
- `R`: reset
- `Tab`: switch preview/control mode

The left panel also exposes all six clips, playback pause, speed, reset, and
runtime skeleton visibility.

Walk uses an eight-pose contact/down/passing/up cycle. Run uses a twelve-pose
contact/compression/passing/push/flight cycle based on the supplied running
reference, with separate root compensation for the differently drawn front and
back legs.

## Rebuild Parts

From this directory:

```powershell
node tools\detect_source_orientation.js `
  --image assets\character_source.jpg `
  --output assets\source_orientation.json

python tools\character_parts.py `
  --source assets\character_source.jpg `
  --cutout assets\character_cutout.png `
  --spec tools\character_parts_spec.json `
  --orientation assets\source_orientation.json
```

The command writes cropped PNG files to `assets/parts/`, runtime placement data
to `assets/parts_manifest.json`, and mask diagnostics to `captures/`.

Source direction is not assumed. The detector uses the local BlazePose Heavy runtime and
records the image hash, original facing, confidence, and landmark evidence in
`assets/source_orientation.json`. Right-facing input is mirrored together with every
polygon, pivot, extension, and local offset into the canonical left-facing rig space.
Ambiguous detection or stale evidence blocks export; a visual agent or user must then
review the image and supply `user_confirmed_visual` evidence instead of guessing.

## Verification

```powershell
$godot = 'D:\Tools\Godot\Godot_v4.6.3-stable_win64_console.exe'

& $godot --headless --path . --script res://tests/test_animation_contract.gd
& $godot --headless --path . --script res://tests/test_animation_rig.gd
& $godot --headless --path . --script res://tests/test_character_state.gd
& $godot --headless --path . --script res://tests/test_joint_pose_capture.gd
& $godot --headless --path . --script res://tests/test_main_scene.gd
& $godot --headless --path . --script res://tests/test_parts_manifest.gd
& $godot --headless --path . --script res://tests/test_segmented_rig.gd
& $godot --path . --script res://tests/test_poolside_weighted_mesh.gd
& $godot --path . --script res://tests/test_hscene_pool_weighted_mesh_scene.gd
& $godot --path . --script res://scripts/capture_runner.gd
```

Representative contact, passing, airborne, attack, kneeling, defeat, and
skeleton-overlay frames are written to `captures/`.
`walk_cycle_sheet.png` and `run_cycle_sheet.png` show every locomotion pose.

## Limitation

The source is a single flattened illustration, so pixels hidden behind the
torso and armor are locally extended at joints. The rig supports broad side-view
motion, but a full character turn would require newly painted back-facing art.
# Animation QA

Run the complete animation evidence pipeline with:

```powershell
.\tools\run_animation_qa.ps1
```

This command parses the QA scripts, runs every `tests/test_*.gd`, deletes and regenerates
`qa/latest`, verifies source and orientation hashes, and checks both
`geometry_report.json` and
`reference_report.json`. The run reference contract stores all 12 source-sheet crops,
screen-space landmarks, phase mappings, and per-sample polarity constraints. A horizontally
mirrored pose, swapped lead/trail limbs, or wrong phase fails before visual review.

The command intentionally
exits with `VISUAL_REVIEW_REQUIRED` until a separate visual reviewer examines the clean and
diagnostic sheets and writes the structured report described by
`qa/visual_report.example.json`.

Then run:

```powershell
.\tools\run_animation_qa.ps1 -VisualReport .\path\to\visual_report.json
```

The animation author must not approve their own render. The visual reviewer receives only
`visual_review_packet.json`, `rig_contract.json`, the reference contract/image, and the
generated sheets. Diagnostic run frames show the exact numbered target pose in magenta.
Ordinary test output or free-form text such as "looks good" is not completion evidence.
User approval remains required after geometry, reference, and visual gates pass.
# Side-by-Side Spine JSON Comparison

The main scene now renders two synchronized versions of the character:

- `HAND AUTHORED`: the original Godot-built segmented rig.
- `SPINE JSON IMPORT`: a second Skeleton2D assembled from
  `assets/spine/character.spine.json`.

Both sides share the animation buttons, preview time, pause, speed, facing, and
skeleton visibility controls.

Regenerate the comparison fixture after changing the authored rig:

```powershell
node tools/build_spine_character_fixture.js
```

Render the six visual comparison captures:

```powershell
godot --path . --script res://tests/shot_side_by_side.gd
```

The current native importer supports connected bones, rigid PNG region
attachments, slot order, attachment visibility, weighted mesh attachments, deform
timelines, and rotate/translate/scale bone timelines. Atlas pages and constraints
are not yet imported.

## Poolside Weighted-Mesh Scene

`hscene_pool.tscn` is the integrated poolside clicker scene. It uses
`assets/poolside/spine/poolside.spine.json`, where `girl_body` is a single
weighted mesh bound to the girl skeleton instead of the old rigid region
fallback.

Run it with:

```powershell
godot --path . hscene_pool.tscn
```

Capture the weighted mesh rest/thrust proof frames with:

```powershell
godot --path . --script res://tests/shot_poolside_weighted_mesh.gd
```

## LaMa Flat-Color Inpainting Prototype

Download the local ONNX model once:

```powershell
python tools/download_lama_model.py
```

Generate arm and leg comparisons:

```powershell
python tools/lama_flat_inpaint.py
```

Results are written to `captures/lama_inpaint/`. Each case includes a median
skin-color baseline, a LaMa result, a four-panel comparison, and an alpha-only
`*_lama_patch.png` suitable for overlay testing. The prototype never overwrites
the current files under `assets/parts/`.

## Overlapping Character Separation Demo

Generate the two-character separation and rear-layer fill demo:

```powershell
python tools/overlap_character_lama.py
```

The case configuration is in `tools/overlap_character_case.json`. Results are
written to `captures/overlap_lama/` and include transparent front/rear layers,
binary masks, the estimated hidden region, raw LaMa output, a rear-palette
constrained fill, a recomposite, `comparison.png`, and a machine-readable
`report.json`.

The palette constraint is intentional: raw LaMa can borrow skin color from the
front character even when asked to remove that character. Pixels whose Lab
color is inconsistent with the nearest visible rear-character palette are
replaced with a smoothed rear-layer color field.
