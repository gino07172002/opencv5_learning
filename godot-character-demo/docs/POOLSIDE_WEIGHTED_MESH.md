# Poolside Weighted Mesh Integration

The poolside clicker scene is integrated as `hscene_pool.tscn`.

The scene loads `assets/poolside/spine/poolside.spine.json`. In the integrated
version, `girl_body` is a single weighted mesh attachment bound to the girl
skeleton, not the older rigid region fallback.

Key runtime pieces:
- `scripts/spine_importer.gd` imports standard Spine weighted vertices as
  bone-local bind coordinates and calls `WeightedMeshAttachment.setup(..., true)`.
- `scripts/weighted_mesh_attachment.gd` skins each vertex from bone-local bind
  space into skeleton-local mesh vertices every frame.
- `scripts/hscene_pool_player.gd` frames the weighted poolside rig in the
  1280x720 scene and drives the four animation phases from click rate.
- `scripts/hscene_pool_overlay.gd` renders the progress bar, state overlay, and
  stroke hit effect.

Verification:
- `tests/test_poolside_weighted_mesh.gd` proves `girl_body` imports as
  `MeshInstance2D`, has finite bounds at rest and during thrust, and actually
  moves.
- `tests/test_hscene_pool_weighted_mesh_scene.gd` proves `hscene_pool.tscn` uses
  the weighted mesh and frames it inside the viewport.
- `tests/shot_poolside_weighted_mesh.gd` writes rest/thrust proof frames to
  `captures/_chk_poolside_mesh_rest.png` and
  `captures/_chk_poolside_mesh_thrust.png`.

Run:

```powershell
godot --path . hscene_pool.tscn
```

Verify:

```powershell
godot --path . --script res://tests/test_poolside_weighted_mesh.gd
godot --path . --script res://tests/test_hscene_pool_weighted_mesh_scene.gd
godot --path . --script res://tests/shot_poolside_weighted_mesh.gd
```
