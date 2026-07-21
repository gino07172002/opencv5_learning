# Anime Cutout Studio User Manual

Anime Cutout Studio is a CPU-only interactive tool for cutouts, character separation, part layering, and occlusion repair. This guide uses the bundled [`dryad.jpg`](../dryad.jpg) to demonstrate the complete workflow.

The application is designed for three common jobs:

1. Separate complete characters from a multi-character illustration.
2. Use CLIPSeg text prompts to add a character/object or split a character into layered Parts.
3. Repair occluded regions and export transparent PNG, edited images, layered PSD, or a resumable project.

## 1. Install, download models, and launch

Python 3.10 or later is required. Standard Windows and macOS Python installers normally include tkinter. On Linux, you may need to install `python3-tk` separately.

From the repository root, create a virtual environment:

```bash
python -m venv .venv
```

Activate it:

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
# Linux / macOS
source .venv/bin/activate
```

Install dependencies, download the models, and launch the application:

```bash
pip install -r requirements.txt
python tools/download_models.py
python run.py
```

The model download is approximately 1.7 GB and is only required once. Existing files are skipped, so it is safe to rerun the download command after an interruption.

## 2. Interface overview

![The complete Anime Cutout Studio window](manual/01-ui-overview.jpg)

| Area | Purpose |
|---|---|
| Top row | Open images/projects, save projects, Auto separate, switch modes, and open Preview |
| Second row | Inpaint controls, brush size, highlight color, and PNG/image/PSD export |
| Layers / workspaces | Switch between Main and isolated character workspaces |
| Characters | Top-level character/object list, Subject name, and gender controls |
| Cut / Split | CLIPSeg text cuts, box cuts, Auto set, Parts tree, and prompt-point management |
| Main Canvas | Displays the image, masks, points, boxes, and Inpaint paint mask |
| Navigator | Zoom, Fit, and quick viewport navigation |
| Embedded Preview | Shows the transparent result that will actually be exported |
| Status bar | Reports the current operation, progress, completion, or error |

When the left panel is taller than the window, place the pointer over it and use the mouse wheel to scroll. The wheel zooms the image when the pointer is over the main Canvas.

## 3. Character, Part, and Workspace concepts

### Character

Each item in `Characters` is a top-level separated subject. Despite the label, it may be a person, sword, animal, prop, or any other object.

Characters can be created in three ways:

- **Auto separate** detects all people in the image.
- **New character from text** searches the whole image with CLIPSeg.
- **Add character** creates an empty item for manual point-based segmentation.

### Part

A Part is a region inside a Character, such as `hair`, `head`, `torso`, or `left forearm`. Parts appear in `Parts (tree)`, can contain child Parts, and can be exported as PSD layers or a Spine tree.

### Workspace

`Main` is the original workspace. **Isolate** moves the selected Character and its Parts into an independent Workspace, where cutting, brushing, and Inpaint edits do not affect Main.

## 4. Quick complete-character cutout

### 4.1 Open an image

Click **Open…** and choose a JPG, JPEG, PNG, BMP, or WebP image.

![dryad.jpg loaded in the complete application window](manual/02-image-loaded.jpg)

After loading, the Characters list is empty. You can now:

- Click **Auto separate** to detect all people.
- Use **New character from text** to find a specific character or object.
- Type a Subject and click **Add character** to create one manually.

### 4.2 Automatically separate people

Click **Auto separate** and wait for the status bar to report completion.

![Characters detected and separated by Auto separate](manual/03-auto-separated.jpg)

Auto separate performs the following steps:

1. Detect people and faces.
2. Build one SAM2 mask per person.
3. Classify gender with the WD tagger.
4. Keep Character masks mutually exclusive so that two Characters never own the same pixel.

Overlay colors:

- Blue: male.
- Pink: female.
- Other colors: unknown gender or a custom object.

> **Auto separate rebuilds the Characters list in the active Workspace.** Save the project before rerunning it if you have already refined masks or created Parts.

### 4.3 Select, rename, and correct gender

Select a Character from the `Characters` list. Clicking the Canvas does not change the selected Character.

- Enter a value in `Subject` and press Enter to rename the selected Character.
- **Male** / **Female** manually assigns gender.
- **Re-detect** reruns gender classification for Characters in the active Workspace.
- `Remove` removes the selected Character when no Part is selected.

## 5. Refine a Character mask with prompt points

Select a Character and switch to **Cut** mode.

![Dryad selected with positive and negative prompt points](manual/04-character-refine.jpg)

| Action | Meaning |
|---|---|
| Left-click | Green positive point: this pixel belongs to the current Target |
| Right-click | Red negative point: this pixel does not belong to the current Target |
| **Delete point**, then click near a point | Remove the nearest positive or negative point |
| Shift + left/right-click | Quickly remove a nearby point |

SAM2 recalculates the Target after each point edit. Watch the embedded Preview while refining: the colored overlay on the Canvas is an editing aid, while Preview shows the actual transparent export.

Typical corrections:

- A neighboring arm leaked into the mask: add a negative point on that arm.
- A foot, hair strand, or clothing edge is missing: add a positive point there.
- A point made the result worse: delete that point instead of restarting.

## 6. Whole-image CLIPSeg: create a Character or object from text

This route does not require Auto separate or a selected Character.

1. Enter a short English search cue in `Text`, such as `woman`.
2. Click **New character from text**.
3. CLIPSeg searches the whole image and SAM2 segments the located region.
4. The result is added to Characters, named after the Text cue, and selected automatically.

![Creating a top-level Character by searching for woman](manual/05-clipseg-whole-woman.jpg)

Enter another prompt, such as `man`, to add a second top-level Character.

![Creating a second top-level Character by searching for man](manual/06-clipseg-whole-man.jpg)

Whole-image text search is useful when:

- You only want one particular person.
- The person detector missed a subject.
- You want a non-person object such as a sword, pet, or hat.

Tips:

- English prompts are generally the most reliable.
- Short concrete nouns work better than long descriptions: `woman`, `man`, `hair`, or `tree`.
- A new text-created object starts with gender `?`; use Male, Female, or Re-detect when appropriate.
- If confidence is too low, try a synonym, a larger object category, or create an empty Character manually.

## 7. Create an empty Character manually

When both automatic routes are unsuitable:

1. Enter a name in `Subject`.
2. Click **Add character**.
3. The new Character initially has an empty mask.
4. Add positive points on regions that belong to it.
5. Add negative points to exclude incorrect regions.

**Add character** and **New character from text** are different: the former creates an empty manual target, while the latter first searches the entire image with CLIPSeg.

## 8. Use CLIPSeg to cut a Part inside a Character

This is the second text workflow, and it requires a selected Character.

1. Select a Character.
2. Enter the output node name in `Layer name`, for example `hair`.
3. Enter the CLIPSeg search cue in `Text`, for example `hair`.
4. Click **Cut by text**.

![Cutting a hair Part inside woman with CLIPSeg](manual/07-clipseg-part-hair.jpg)

### Layer name versus Text

| Field | Purpose |
|---|---|
| `Layer name` | Node/layer name used in the Parts tree, PSD, and Spine export |
| `Text` | The actual CLIPSeg search cue |

They may differ. For example, use `front_hair` as the Layer name and `hair` as the Text cue.

### Target controls the search domain

- Character selected, no Part selected: create a root Part under the Character.
- Part selected in the tree: search only inside that Part and create a child Part.

For example, select `head`, then cut `face`. Target becomes `Character ▸ head`, and face is nested under head.

### Refine a Part

Select a Part in the tree. In Cut mode, positive/negative points now refine that Part rather than the whole Character. Preview also switches to the selected Part.

## 9. + Box, Auto set, and Solid fill

### + Box

When text search is inaccurate:

1. Enter a `Layer name`.
2. Click **+ Box**.
3. Left-drag a rectangle on the Canvas.
4. SAM2 creates a Part using the rectangle as its prompt.

If a parent Part is selected, the new box-created Part is nested under it.

### Auto set

Select a Character or parent Part and click **Auto set**. The application attempts to create:

- hips, torso, head, face, hair
- left/right upper arm
- left/right forearm
- left/right thigh
- left/right calf

![Parts tree created by Auto set](manual/08-auto-set-parts.jpg)

Left and right are assigned from the viewer's image-space perspective. Low-confidence results are skipped instead of being forced; use **+ Box**, prompt points, or Brush for missing Parts.

### Solid fill

**Solid fill (close interior holes)** is enabled by default. It closes small interior holes caused by highlights, patterns, or shadows.

- Keep it enabled for ordinary opaque characters and clothing.
- Disable it for translucent fabric, fine hair, or intentionally open regions.

## 10. Edit a Part directly in Brush mode

Brush directly changes a Part mask without rerunning SAM2.

1. Select a Part in the tree.
2. Switch to **Brush**.
3. Adjust the Brush radius with the top slider.
4. Left-drag to add to the Part mask.
5. Right-drag to erase from the Part mask.

Brush only edits a selected Part. If no Part is selected, the status bar asks you to select a tree node first.

Brush is useful when:

- Only a small edge needs correction.
- SAM2 repeatedly selects the wrong nearby region.
- A hard local mask edit is preferable to another model pass.

## 11. Isolate and Workspace editing

Select a Character and click **Isolate**. The Character and its Parts tree move into an independent Workspace.

![woman moved to an isolated Workspace](manual/09-isolated-workspace.jpg)

An isolated Workspace:

- Uses the same Canvas dimensions and coordinates as Main.
- Has independent image, Character, Parts, and Inpaint state.
- Displays `⧉` next to its name.
- Can be returned to Main with **Merge back**.

Use Isolate before detailed single-character refinement, local Inpaint work, or Part cutting that should not be influenced by neighboring Characters.

## 12. Repair an occluded region with Inpaint

Inpaint uses LaMa to replace the painted area using surrounding pixels. It is a context-fill operation, not a full limb-generation system.

1. Save the project first.
2. Switch to **Inpaint**.
3. Adjust the Brush size.
4. Left-drag over the area to replace. Red indicates the Inpaint mask.
5. If the mask is wrong, click **Clear paint** and repaint it.
6. Click **Inpaint fill** and wait for the status bar.

![The red mask before Inpaint fill](manual/10-inpaint-mask.jpg)

![The image after LaMa Inpaint](manual/11-inpaint-result.jpg)

Recommendations:

- Let the mask cross an existing edge and include some surrounding texture.
- Use it for small or medium occlusions, background continuation, and local defects.
- Do not expect it to invent an entire arm, face, or large garment.
- The result is baked into the active Workspace image.
- Existing Character/Part masks do not automatically follow the new pixels; refine or recut them as needed.

## 13. Zoom, pan, Navigator, and Preview

### Main Canvas

| Action | Result |
|---|---|
| Mouse wheel | Zoom around the pointer |
| Middle-button drag | Pan the Canvas |
| Space + left-drag | Pan the Canvas |
| Navigator `−`, `+`, or slider | Change zoom |
| **Fit** | Reset to a whole-image fit |
| Click/drag in Navigator | Recenter the main view |

### Embedded Preview

- Shows the selected Character or Part on transparency.
- Drag its title bar to move it.
- Drag its lower-right grip to resize it.
- Drag its content to a compatible paint application to export a tightly cropped PNG.

### Pop-out Preview

Click **Preview ↗** in the toolbar or the arrow in the embedded Preview.

![The complete application with the Cutout preview window](manual/12-preview-export.jpg)

The pop-out Preview supports:

- Checkerboard, black, white, gray, magenta, and green backgrounds.
- Wheel zoom.
- Left-drag pan.
- `−`, `+`, percentage display, and **Fit**.

Switch backgrounds to reveal white fringes, dark fringes, accidental transparency, or missing pixels before export.

## 14. Save, export, and resume

| Button | Output |
|---|---|
| **Save project** | `.acstudio` containing all Workspaces, images, Characters, Parts trees, masks, prompt points, names, genders, and any pending Inpaint mask |
| **Open project** | Reopen an `.acstudio` file and resume editing |
| **Save cutout** | Tightly cropped transparent PNG of the selected Part, or selected Character when no Part is selected |
| **Save image** | Full active-Workspace image as PNG or JPEG |
| **Save PSD** | Layered PSD containing exportable Characters and Parts from all Workspaces |

### Drag export

- Drag from the embedded Preview to a paint application: tightly cropped PNG.
- Drag from Characters or the Parts tree to a compatible Spine editor: `.spinetree.json` with hierarchy, placement, and image data.

See [SPINETREE_FORMAT.md](SPINETREE_FORMAT.md) for the SpineTree contract.

## 15. Mouse and mode reference

| Mode/state | Left button | Right button | Drag behavior |
|---|---|---|---|
| Cut + Character | Add positive point | Add negative point | None |
| Cut + Part | Add positive point | Add negative point | None |
| Delete point | Delete nearby point | Delete nearby point | None |
| Brush + Part | Add Part mask | Erase Part mask | Continuous brush |
| Inpaint | Add Inpaint mask | None | Continuous paint |
| + Box | Start box | None | Create SAM2 box prompt |
| Canvas navigation | Space + drag pans | None | Middle-drag also pans |

## 16. Troubleshooting

### Auto separate did not find a Character

- Try **New character from text** with `woman`, `man`, or `person`.
- Or create an empty Character and add positive points manually.

### New character from text cannot find the object

- Use a shorter English noun.
- Search for a larger concept; `woman` is more reliable than `butterfly on her finger`.
- For tiny or background-like objects, create an empty Character manually.

### Cut by text produces no Part

- Confirm that a Character is selected.
- If a parent Part is selected, CLIPSeg only searches inside that Part.
- Try **+ Box**.
- Finish the mask with prompt points or Brush.

### Clicking the Canvas does not select another Character

Canvas clicks add prompt points in Cut mode. Select Characters from the list.

### Preview and Canvas look different

The Canvas shows editing overlays, points, and highlights. Preview shows the actual transparent result. Use Preview as the export reference.

### Inpaint has little visible effect

- A mask covering only blank pixels may not provide enough context.
- Extend the mask slightly across an existing texture edge.
- LaMa is not intended to generate a complete new limb.

### The first action is slow

Models are loaded lazily. The first Auto separate, CLIPSeg, or Inpaint operation loads its model before running. Actual time depends on CPU, memory, and image size. Watch the status bar and wait for the current operation to finish.

## 17. Known limitations

- When bodies interpenetrate, a model cannot always infer which limb belongs to which Character. Interactive prompt points remain necessary.
- CLIPSeg can struggle with tiny objects, abstract prompts, long descriptions, and some anime styles.
- Auto set conservatively skips low-confidence Parts, so every default Part is not guaranteed.
- Inpaint is context fill, not a pose or anatomy generator.
- All models run on CPU without PyTorch, but large images may still take time.

For model sources and third-party licenses, see [NOTICE](../NOTICE).
