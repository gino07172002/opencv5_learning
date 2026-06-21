# Anime Instance SAM — separate overlapping characters (CPU-only)

Splits **overlapping anime characters into one mask per person**, including the
hard case the sibling projects fail on: a **dark-skinned and a light-skinned
character whose bodies touch**. A single foreground matte (ISNet, in
`../anime-seg-detect`) merges everyone into one blob; the gender project's
"person-box ∩ foreground" masks bleed across overlapping boxes. This project
uses **box-prompted SAM** so each character gets an *instance* mask that follows
real image edges — and resolves overlaps so every pixel belongs to one person.

No PyTorch at runtime: **SAM2** runs through **onnxruntime** (CPU), the detectors
and the matte through **OpenCV 5 `cv2.dnn`**.

## Why this separates dark/light overlapping bodies

SAM segments **one object per prompt** by following actual edges. Prompted with
each character's detection box, its mask stops at *that* character's silhouette
— so where a dark-skinned body overlaps a light-skinned one, the boundary lands
on the skin-tone seam between them instead of swallowing both. Per-pixel argmax
of the instance masks then assigns each foreground pixel to exactly one person.

Two things make this actually work on tangled NSFW art (a box prompt alone, or
MobileSAM, under-segments — it grabs a torso patch):

1. **SAM2 (hiera-tiny), not MobileSAM.** SAM2 segments overlapping bodies far
   more cleanly; on `h.jpg` the main character went from a broken ~2% mask to a
   full ~26% body. This was the single biggest fix.
2. **Face-anchored positive + negative points.** A face sits on exactly one
   person, so each character's own face is a reliable **positive** anchor, and
   every *other* character's face is a precise **negative** point that pushes
   the seam onto the real boundary between two overlapping bodies. Then one
   SAM2 mask-refinement pass cleans the edge.

## How it works

```
detect (YOLOv8 person + face)              ← reused from ../anime-gender-detect
        │   associate each face with the person box it sits in
        ▼
SAM2 encoder (once per image) ─► SAM2 decoder (once per character)
        │   prompt = box + own-face positive points + other-faces negatives,
        │   then a mask-refinement pass; clip to the box
        ▼
refine: × anime foreground matte (ISNet)   ← reused from ../anime-seg-detect
        │   drops background that leaked past the box edge
        ▼
resolve overlaps: per-pixel argmax of instance probs → one label per pixel
```

## 1. Requirements

- **OpenCV 5** with DNN (local build `D:\opencv5`; override `INSTSAM_OPENCV_ROOT`).
- Python 3.10+, `numpy`, `onnxruntime`, `huggingface_hub`.

```bash
pip install -r requirements.txt
```

## 2. Get the models

```bash
python tools/download_models.py     # SAM2-hiera-tiny encoder + decoder (~155 MB)
```

The YOLOv8 person/face detectors and the ISNet matte are **reused** from the
sibling projects (not re-downloaded). If those folders are missing:

```bash
(cd ../anime-gender-detect && python tools/download_models.py)
(cd ../anime-seg-detect    && python tools/download_model.py)
```

## 3. Usage

```bash
python separate_instances.py samples/h.jpg              # overlay + per-instance masks
python separate_instances.py samples/h.jpg --cutouts    # also transparent RGBA per person
python separate_instances.py samples/ --batch
python separate_instances.py samples/h.jpg --no-save    # print only
python separate_instances.py samples/h.jpg --no-fg      # skip matte refinement (SAM only)
python separate_instances.py samples/h.jpg --conf 0.25  # tune the person detector
```

Outputs in `outputs/`:

| File | What |
|------|------|
| `<name>_instances.png` | all instances colored + boxes + indices (inspection) |
| `<name>_mask<k>.png` | binary 0/255 mask for character *k*, after overlap resolution |
| `<name>_cutout<k>.png` | transparent RGBA cutout of character *k* — with `--cutouts` |

## 4. Architecture

```
separate_instances.py        CLI: instance overlay + per-instance masks/cutouts + --batch
instsam/
  cv_loader.py               Imports cv2 from the local OpenCV 5 build
  detectors.py               YOLOv8 person/face detectors (vendored from gender project)
  sam.py                     SAM2 encoder + decoder; box + positive/negative point prompt
  animeseg.py                ISNet matte (reused model) for background refinement
  pipeline.py                detect → face-anchored SAM2 per person → refine → argmax
  config.py                  Asset paths (reuses sibling models; env-overridable)
tools/
  download_models.py         Fetch SAM2-hiera-tiny encoder + decoder ONNX from Hugging Face
```

## Results on the samples (6/6)

Clean separation on adjacent/overlapping characters with differing skin tones,
e.g. `af6fd972` (dark-haired male / green-skinned female / elf / pale female →
4 distinct masks), `simple.jpg` (4 girls), and `2667e33f` (dark male / green
female / pale female / purple male, each cut along its contact seam). On `h.jpg`
the dark-skinned male and the light-skinned girl beside him are split along the
arm/body boundary where he holds her.

### Notes / limits (honest)

- **Heavy occlusion**: a character mostly hidden behind others (only a sliver
  visible) can lose the argmax for its few pixels and shrink to near-zero (the
  background figure in `2667e33f`, ~0.2%). It's detected but barely segmented —
  there simply aren't many visible pixels to assign.
- **Contact seams** between two touching bodies are mostly clean but can be
  slightly ragged (the argmax cut). Add `--no-fg` to compare raw SAM2 masks
  without the matte gate.
- **Speed**: SAM2-hiera-tiny is heavier than MobileSAM (encoder ~134 MB), so the
  one-time encode per image is a few seconds on CPU; each per-character decode is
  cheap. For more body coverage still, a larger SAM2/SAM ONNX can be dropped in
  via `--sam-encoder/--sam-decoder`.
- All CPU. SAM2 via onnxruntime; detectors + matte via `cv2.dnn`.
```
