# Anime Cutout Studio — interactive separate + inpaint (CPU-only)

An interactive **tkinter** GUI for the hard case we kept hitting: **overlapping
male/female anime characters**. It lets you (1) cut each character out cleanly
with a *human in the loop* where the automatic split is wrong, and (2) **inpaint**
the parts of a character that were never drawn because a neighbour occluded them.

It does **not** reimplement segmentation or inpainting — it wires together a set
of pre-trained ONNX models, each run on CPU through onnxruntime or OpenCV's
`cv2.dnn`. `tools/download_models.py` fetches them all (see [NOTICE](NOTICE) for
sources and licenses):

| Step | Model | Engine |
|------|-------|--------|
| Instance separation (box + your points) | SAM2-hiera-tiny | onnxruntime |
| Foreground matte refinement | ISNet (anime-seg) | cv2.dnn |
| Person / face detection (prompts) | YOLOv8 (anime person/face) | cv2.dnn |
| **Gender label per character** (male/female) | WD ViT tagger | cv2.dnn |
| **Natural-language "find" by prompt** | CLIPSeg | cv2.dnn |
| Inpaint occluded regions | LaMa | onnxruntime |

All CPU, no PyTorch at runtime.

## Why human-in-the-loop

Pure pixel segmentation can't always tell *whose* limb is whose when bodies
interpenetrate (a dark-skinned arm wrapping a light-skinned body, etc.) — that's
a semantic/pose question. So instead of chasing a perfect automatic result, this
tool makes the **correction one or two clicks**:

- **Left-click** a spot → "this *is* the selected character" (SAM2 positive point)
- **Right-click** a spot → "this is *not*" (negative point — pushes the mask off a
  neighbour)

The mask re-runs instantly after each click. Then **Inpaint mode** lets you paint
over a hole (e.g. a hip hidden behind another body) and LaMa fills it.

## 1. Install

Python 3.10+ (tkinter ships with the standard Windows/macOS installers; on Linux
install `python3-tk`). Then, from the repo root:

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate
# Linux/mac: source .venv/bin/activate
pip install -r requirements.txt
```

This installs the pip OpenCV 5 wheel — no local OpenCV build needed. (If you
already have a local OpenCV 5 build you'd rather use, set `INSTSAM_OPENCV_ROOT`
to its root and it takes precedence.)

## 2. Download the models (once, ~1.7 GB)

```bash
python tools/download_models.py
```

Fetches every model into `models/` from public Hugging Face repos. Already-present
files are skipped, so it's safe to re-run.

## 3. Run

```bash
python run.py
```

## 4. Workflow

For illustrated, step-by-step walkthroughs with screenshots, see the
[Traditional Chinese manual](docs/MANUAL.md) or the
[English manual](docs/MANUAL_EN.md).

1. **Open…** an image, or **Open project** to resume a saved `.acstudio` edit.
2. **Auto separate** — SAM2 finds each person, gives them a mask, and labels each
   **male/female** (WD tagger). The list shows `#1 M / #3 F …` and the overlay is
   **blue = male, pink = female** (instances stay separate, not merged by gender).
3. **Text box — two ways to use it:**
   - **Find existing** — type a prompt (`a man`, `the woman in red`); CLIPSeg
     scores each *separate* instance already in the list and selects the best
     match. Zero-shot way to grab "the male / the female" without hunting.
   - **Cut new object** — type *anything* (`a sword`, `a crown`, `a dog`);
     CLIPSeg locates it and SAM2 cuts it out as a **new** entry in the list,
     independent of the person detector. This is how you separate things that
     aren't male/female — no need to draw a box. (You can still draw one with
     **+ Add by box** for precise control.)

   You can fix a label by selecting an entry and clicking **Male**/**Female**, or
   **Re-detect genders**. Set a custom **Name** for the selected entry when you
   want the saved project/list to use a semantic label. **Remove** drops the
   selected entry. So the list is a general set of whatever you've found, cut,
   or carved out.
4. **Separate mode** — pick a character in the left list, then:
   - left-click parts that belong to them (positive),
   - right-click parts that don't, e.g. a neighbour's limb bleeding in (negative).
   The mask updates after each click. Masks are kept mutually exclusive
   (per-pixel argmax) so two characters never share a pixel.
   To delete a correction point, click **Delete point** and then click near the
   green/red point, or hold **Shift** and click near it.
5. **Inpaint mode** — pick a character, paint (drag) over the area it's missing
   due to occlusion, set the **Brush** size, then **Inpaint fill** (LaMa). The
   fill is baked into the working image; re-separate if you want masks to follow.
6. **Save project** writes one `.acstudio` file containing the edited image,
   characters, names, boxes, positive/negative points, restored masks, and paint
   mask. **Save cutout** writes the selected character as a transparent PNG;
   **Save image** writes the (possibly inpainted) full image.

A **Cutout preview** thumbnail under the character list shows the selected
character's cut-out (transparent background on a checkerboard), updating live as
you click to refine — so you see the actual result without leaving the main view.
The whole subject is always fit into the frame (never cropped). Click **Open
preview window ↗** for a separate, freely-resizable window — drag its corner to
make the preview as large as you like; it re-fits the whole cutout on resize.

## 5. Layout

```
run.py                     Launch the GUI
tools/download_models.py   Fetch all models into models/
studio/
  backend.py               Studio: lazy models, SAM2 separation, exclusive masks, LaMa
  app.py                   tkinter UI: canvas, character list, click/paint handlers
  _bootstrap.py            Wire up vendored packages + model paths
vendor/                    Bundled helper packages (see NOTICE)
models/                    Downloaded model files (git-ignored)
```

### Notes / limits (honest)

- **Interpenetrating limbs** (an arm wrapped around another body) are exactly why
  this is interactive — a couple of negative clicks fix what the automatic split
  gets wrong; a perfect one-shot result isn't expected.
- **Speed**: SAM2 encode is a few seconds per image (once); each correction click
  is a fast decode. LaMa inpaint is ~tens of seconds per fill on CPU. Work runs in
  a background thread so the UI stays responsive; the status bar shows progress.
- **Inpaint is context-fill, not generation** — LaMa reconstructs plausible
  surrounding texture, best for small/medium occluded patches, not whole limbs.
- Masks/inpaint quality inherit from the underlying models; this tool is the
  interactive glue, not a new model.

## License

Apache-2.0 (see [LICENSE](LICENSE)). Downloaded model weights are third-party and
carry their own licenses — see [NOTICE](NOTICE).
