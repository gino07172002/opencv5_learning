# Segmented Character Rig Design

## Goal

Replace the current single weighted `Polygon2D` with a layered cutout rig. Limbs must rotate as rigid parts around explicit joints, while hair and ribbons may use limited secondary deformation. Keep the existing Godot controls and the `idle`, `walk`, `run`, `attack`, `kneeling`, and `defeat` clips.

## Source Treatment

- Use `470a8a26-cc36-4895-b5e8-df3919f473cf.jpg` as the neutral source pose.
- Use `04ad88a5-5a08-4647-8ceb-c4d5e07b7023.jpg` only as motion and silhouette reference.
- Preserve the source costume, colors, face, and proportions.
- Extend or locally repair pixels hidden behind the torso, hair, shoulder armor, hips, and knee armor.
- Add transparent overlap margins around shoulder, elbow, hip, knee, ankle, neck, and waist joints.

## Part Inventory

The output set will contain 21 cropped transparent PNG parts:

1. Back hair mass
2. Back ribbon tails
3. Back upper arm and shoulder armor
4. Back lower arm
5. Back hand
6. Back upper leg
7. Back lower leg
8. Back foot
9. Torso and chest costume
10. Abdomen and pelvis
11. Neck
12. Head and face
13. Front hair and bangs
14. Front ribbon knot
15. Front upper arm
16. Front lower arm
17. Front hand
18. Front upper leg
19. Front lower leg
20. Front foot
21. Sword color block

Small armor plates remain attached to the limb whose motion they follow. A plate becomes independent only if attachment causes visible sliding.

Each crop is registered in `parts_manifest.json` with its texture path, source-image offset, owning bone, local pivot, and default `z_index`. Cropped textures avoid loading 21 full-size transparent canvases while preserving exact reconstruction coordinates.

## Layer Order

Back hair and back ribbon tails render first, followed by the back arm, back leg, torso, pelvis, front leg, front arm, neck, head, front hair, front ribbon knot, and weapon. The exact order may be adjusted per animation only when a limb crosses the torso during attack.

## Godot Rig

- Keep one `Skeleton2D` with named `Bone2D` nodes.
- Attach each rigid image part to its corresponding bone through a pivot `Node2D`.
- Use `Sprite2D` parts instead of one full-character `Polygon2D`.
- Place pivots at anatomical joints and store all rest transforms in source-image coordinates.
- Build the `PartsRoot` hierarchy from `parts_manifest.json`; reject missing textures, bones, or pivot data with explicit errors.
- Split torso motion into hips, spine, and chest so kneeling and defeat do not rotate the entire character as one board.
- Use rigid transforms for arms, hands, legs, feet, head, torso, and pelvis.
- Allow only back hair, ribbon tails, and optionally front bangs to use small segmented rotations or a local mesh.
- Attach the sword to the active hand bone and keep it hidden outside attack.

## Animation Rules

- `idle`: breathing through chest translation/rotation, minor hip counter-motion, hair lag.
- `walk`: alternating hip and shoulder rotation, planted-foot phases, mild vertical root motion.
- `run`: stronger stride, forward torso lean, brief airborne phase, stronger arm swing and hair lag.
- `attack`: anticipation, sword-hand swing, torso follow-through, recovery; weapon remains rigidly attached.
- `kneeling`: hips descend, front knee bends, rear leg folds, torso balances over the support area.
- `defeat`: loss of balance followed by hips, torso, head, and limbs settling at different times.
- Avoid scale deformation on rigid body parts.
- Avoid translating feet during their planted contact interval.

## Scene And API Compatibility

- Preserve the existing animation names, UI buttons, keyboard controls, facing logic, speed control, reset behavior, and skeleton overlay toggle.
- Replace `CharacterMesh` with a `PartsRoot` hierarchy.
- Keep `CharacterRig.play_clip()`, `set_facing()`, `set_skeleton_visible()`, and `current_clip()` compatible with callers.

## Verification

- Add tests that assert all required part textures exist.
- Add a reconstruction check that renders the rest pose and compares its occupied bounds with the source cutout.
- Assert every part has a valid parent bone and expected render layer.
- Assert all six animation clips exist and retain loop or one-shot behavior.
- Capture every animation at representative times with and without skeleton overlay.
- Visually inspect shoulders, elbows, hips, knees, ankles, waist, and neck for gaps, rubber stretching, or incorrect overlap.
- Verify representative joint rotations of at least 35 degrees at shoulders and hips and 60 degrees at elbows and knees without exposing transparent holes.
- Run the Godot project interactively and exercise every UI button after automated checks pass.

## Non-Goals

- No full repaint of the character.
- No 3D model or perspective turn.
- No Spine or Live2D runtime dependency.
- No facial expression system in this pass.
