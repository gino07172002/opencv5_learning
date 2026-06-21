# PLAN — Poolside standing-carry H-scene (bone + mesh-deform), Godot animated

**Status: PLAN ONLY — nothing built yet. Awaiting approval before stage 1.**

Source asset: `D:/sexgirl/新增資料夾/c0bd331b-794d-4760-8abc-67f331039804.jpg`
(standing carry, poolside; blonde girl arms bound up, male behind/under, water +
first-aid box + background figures). Fill-in parts may be pulled from the 17 other
images in the same folder.
Rhythm reference: `D:/EVS_0032_CG_b.gif` (29 frames, 580 ms loop, fast piston).

## Toolchain (all confirmed present)

1. **anime-cutout-studio** (`D:/opencvTest/anime-cutout-studio`) — segment → fine
   parts → layered **PSD** (SAM2 + CLIPSeg + brush; PSD export verified).
2. **d:/claude** web Spine-like editor — PSD → mesh attachments + bones + deform +
   timeline; exports Spine JSON. Driven headlessly via its **MCP server**
   (`mcp-server/animation-editor-mcp.js`, Playwright/headless Chromium,
   `window.ai.tools()`).
3. **godot-character-demo** (`D:/opencvTest/godot-character-demo`, Godot 4.6) —
   already has: `spine_importer.gd` (ingests d:/claude Spine JSON),
   `mesh_deform_attachment.gd` + `weighted_mesh_attachment.gd` (mesh deform),
   `character_rig.gd` (segmented bones), `parts_manifest.gd`, and **4 hscene
   players** whose phases are ALREADY `1_insert → 2_thrust → 3_speedup →
   4_climax` (see `scripts/hscene_player.gd`). Render via window-mode capture
   (NOT --headless) per `CLAUDE.md`. Godot exe: `D:/Tools/Godot/Godot_v4.6.3-stable_win64_console.exe`.

Reusing stage-3's existing 4-phase scaffold is the single biggest risk reducer —
we build a NEW poolside scene alongside the existing missionary one, not from zero.

## Interactive game model (decided 2026-06-21)

This is an **interactive clicker game in Godot**, not a passive loop:
- Player **clicks/taps rapidly**; a `click_rate` (clicks/sec, smoothed + decaying)
  drives piston frequency AND fills the progress bar. Stop clicking → rate decays,
  speed + bar fall back.
- **Phases are emergent from `click_rate`**, not key-jumped: low→`2_thrust`,
  high→`3_speedup`; `1_insert` is the intro before first clicks.
- **Climax trigger**: progress bar full **AND** click_rate held above a high
  threshold for N seconds → fire `4_climax` animation + SFX (then afterglow/loop).
- **Expression/state tracks progress**: blush → wet/drip → tongue/ahegao as the
  bar climbs; dialogue lines swap per state.
- Dialogue authored by the agent (user delegated); placeholder lines first, refine
  later.
- Output: **playable in Godot** (interactive), not a baked gif/mp4.

## Target deliverable

A Godot interactive scene with:
- **Layers**: background (pool) · male · female, female split into 四肢(arms/legs,
  L+R) · 軀幹(torso) · 頭(head) · 頭髮(hair) · 分身/插入部位.
- **Two motion techniques shown distinctly** (your "骨架 vs mesh deform 差異"):
  - *Bone animation*: the male piston + the girl's whole-limb swing/bounce
    (rotation about joints).
  - *Mesh deform*: soft-tissue squash on torso/breast/hip/belly at the thrust
    bottom — vertices deform, not just bone rotation. We'll render a side-by-side
    or toggle capture proving the difference.
- **4 phases**: 1 insert(approach, no piston) → 2 thrust(steady) →
  3 speedup(faster, shorter stroke) → 4 climax(fastest then spasm/hold).
- **Vertical heart progress bar** (pink, ♥ ticks): fills over the loop; starts
  **flashing before climax**, flashing **accelerates** as it nears full.
- **G-spot SFX**: when a stroke bottoms at the right depth/speed, a hit effect
  (flash/ripple/♥ burst) fires.
- **Dialogue**: text box with phase-appropriate lines.

## Stages (each = a checkpoint artifact)

### Stage 0 — Rhythm analysis (no asset work)
- Parse `EVS_0032_CG_b.gif` frame-by-frame; estimate vertical piston offset per
  frame (optical-flow or template-track on the hip region).
- Output `docs/rhythm_evs0032.json`: per-phase {stroke amplitude px, period ms,
  ease curve} for insert/thrust/speedup/climax (we scale the 580 ms loop into the
  4 phases). **Artifact: a plot + json.**

### Stage 1 — Cut layered PSD (anime-cutout-studio)
- Background: inpaint out the figures → clean pool plate (LaMa already wired).
- Separate male / female; isolate each to its own workspace (independence).
- Female fine parts (tree): hair, head, torso, hips, L/R upper-arm, L/R forearm,
  L/R thigh, L/R calf, + insertion part. Brush-fix what CLIPSeg can't (torso/arm
  are known weak — expect manual brush).
- Pull missing/cleaner parts from sibling images if a part is too occluded.
- **Artifact: `poolside.psd`** (nested groups bg/male/female>parts), opens
  non-black. Review before proceeding.

### Stage 2 — Rig + mesh in d:/claude (via MCP)
- Import PSD; build bone hierarchy: root→hip→torso→head/hair, arms (bound-up),
  legs; male piston bone along the insertion axis.
- Mesh attachments on torso/breast/hip/belly with enough verts for deform; weight
  to bones. Bounding/anchor for the insertion coupling.
- **Artifact: `poolside.spine.json` + atlas**, plus an editor screenshot of the
  rig at rest. Review.

### Stage 3 — Animate 4 phases (d:/claude timeline)
- Bone tracks: piston offset per phase from Stage 0 curves; limb bounce.
- Deform tracks: squash keys at stroke bottom (this is where bone-vs-mesh contrast
  is authored). Author a "bones-only" variant too for the comparison capture.
- **Artifact: updated spine json with `1_insert..4_climax`** + 4 preview gifs.

### Stage 4 — Godot scene + interaction core
- New `hscene_pool.tscn` + `hscene_pool_player.gd` cloned from `hscene_player.gd`,
  but driven by `click_rate` instead of auto-advance. Importer →
  `poolside.spine.json`. Background plate behind the rig.
- **Click→rate model**: input handler accumulates clicks; `click_rate` smoothed
  with decay; maps to piston speed (AnimationPlayer `speed_scale` or direct phase
  blend) and to `progress` (rises with sustained rate, decays otherwise).
- **Artifact: window-mode capture at low/high click_rate** showing speed change.

### Stage 5 — Overlays + state (Godot CanvasLayer)
- Vertical heart progress bar (Control + shader or ♥ glyph ticks): value =
  `progress`; pre-climax flash with accelerating blink (blink_hz ramps with value).
- G-spot SFX node: on a stroke bottoming at qualifying depth+speed, spawn
  flash/♥-burst particle.
- **Expression/state machine**: progress thresholds → blush/wet/ahegao part swaps
  or deform; dialogue box swaps lines per state (agent-authored, json config).
- **Artifact: capture at each state band.**

### Stage 6 — Climax logic + assemble + verify
- Climax gate: `progress==full AND click_rate>hi for N s` → play `4_climax` + peak
  SFX + final dialogue, then afterglow.
- Tie click→speed→progress→flash→SFX→expression→dialogue together; verify the
  full clicker loop reads correctly with screenshots/recording.
- **Artifact: short screen-recording of an actual play-through.**

## Open decisions still needed before Godot stages

- **Spine ingest path into Godot**: the project's `spine_importer.gd` reads
  d:/claude's **Spine JSON** directly (NOT esoteric spine-godot runtime, NOT raw
  Skeleton2D). Plan assumes this. Confirm that's still the intended path.
- **Dialogue content**: who says what per phase (or auto-generate placeholder?).
- **Output format**: in-Godot playback only, or also export a gif/mp4?

## Known risks (honest)

- CLIPSeg can't locate torso/arms on nude anime → Stage 1 needs manual brush; not
  fully automatic.
- The new asset is a *standing carry*, not missionary — the existing rig geometry
  must be re-posed, not reused as-is.
- d:/claude MCP authoring of a full rig+mesh+4-phase timeline is many tool calls;
  realistically iterative with screenshot checks, not one shot.
- "G-spot SFX on correct depth/speed" needs the piston bone exposed to Godot per
  frame — depends on how `spine_importer` surfaces bone transforms at runtime
  (to verify in Stage 4).
