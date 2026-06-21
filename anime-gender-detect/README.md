# Anime Gender Detect — male/female character detection (CPU-only, OpenCV 5)

Detects each anime character in an image and labels it **male / female**, with a
labeled overlay, JSON, and optional per-gender masks. No PyTorch — three ONNX
models run through **OpenCV 5 `cv2.dnn`** on CPU.

![gender overlay](docs/example_gender.png)

```
af6fd972.png: 3 female, 1 male
  #1 female [face] F=0.75/M=0.27 box=(3, 99, 346, 763)
  #2 female [face] F=0.99/M=0.50 box=(250, 145, 504, 766)
  #3 male   [face] F=0.06/M=0.91 box=(447, 26, 817, 764)
  #4 female [face] F=1.00/M=0.00 box=(713, 49, 1149, 765)
```

## How it works

1. **Person detection** (YOLOv8, `deepghs/anime_person_detection`) finds each
   character — works even when no face is visible.
2. **Face detection** (YOLOv8, `deepghs/anime_face_detection`) finds faces and
   associates each with its person box.
3. **Gender** (`SmilingWolf/wd-vit-tagger-v3`) classifies each character from the
   **face** crop (most reliable) — or, when there's **no face** (common in
   cropped / H-game art), from the **whole body**, flagged `low-confidence`.

> **Why face-first with body fallback?** Testing showed face crops give clean
> male/female separation (e.g. M=0.91 vs F=1.00), while crops of crowded/
> overlapping bodies confuse the tagger. So faces are preferred; bodies are the
> safety net so faceless images still get a (lower-confidence) answer.

## 1. Requirements

- **OpenCV 5** with DNN (local build `D:\opencv5`; override `GENDERDET_OPENCV_ROOT`).
- Python 3.10+, `numpy`.
- `huggingface_hub` to download models.

```bash
pip install -r requirements.txt
```

## 2. Get the models

```bash
pip install -U huggingface_hub
python tools/download_models.py     # person_detect + face_detect + wd_tagger (+tags)
# Optional, for --masks (per-gender masks): the anime-seg matte in the sibling project
(cd ../anime-seg-detect && python tools/download_model.py)
# Recommended for --masks: SAM2 in ../anime-instance-sam gives clean per-gender
# masks that don't bleed across overlapping bodies (auto-used if present).
(cd ../anime-instance-sam && python tools/download_models.py)
```

## 3. Usage

```bash
python detect_gender.py image.jpg              # labeled image + JSON
python detect_gender.py image.jpg --masks      # also female_mask.png + male_mask.png
python detect_gender.py folder/ --batch
python detect_gender.py image.jpg --no-save    # print only
python detect_gender.py image.jpg --conf 0.25 --face-conf 0.2   # tune detectors
```

Outputs in `outputs/`:

| File | What |
|------|------|
| `<name>_gender.png` | boxes + M/F labels (blue=male, pink=female; `?` = low-confidence) |
| `<name>_gender.json` | per-character gender, scores, source (face/body), box, counts |
| `<name>_female_mask.png` / `<name>_male_mask.png` | per-gender masks — with `--masks` |

The JSON marks each result's `source` (`face`/`body`/`image`) and
`low_confidence`, so you can filter to high-confidence (face-based) results.

## 4. Architecture

```
detect_gender.py             CLI: labeled image + JSON + --masks + --batch
genderdet/
  cv_loader.py               Imports cv2 from the local OpenCV 5 build
  detectors.py               YOLOv8 person/face detectors (letterbox + NMS)
  gender.py                  WD-tagger gender head (1girl/1boy tags)
  pipeline.py                person -> face-or-body -> gender, low-conf flagging
  config.py                  Default asset paths (env-overridable)
tools/
  download_models.py         Fetch the 3 ONNX models from Hugging Face
```

### Notes / limits (honest)

- **Faceless art**: handled via body fallback but flagged low-confidence — the
  body alone is a weaker gender cue than the face.
- **Crowded / interleaved bodies** (overlapping characters): boxes overlap and
  crops bleed into neighbors, so gender can be wrong on tightly tangled art. The
  margin/source flags surface this; prefer `[face]` high-confidence results.
- `--masks`: if the **../anime-instance-sam** sibling (SAM2) is present, masks
  use **SAM2 instance separation** — each character gets a clean per-body mask,
  so a dark-skinned and a light-skinned overlapping character no longer bleed
  into each other's gender mask. Without it, masks fall back to *person-box ∩
  anime-seg foreground* (rectangular, so overlapping neighbors leave residue).
  Force the fallback with `--no-sam-masks`. The console prints which was used.
- All CPU. Models: anime person/face detectors (deepghs, YOLOv8), WD ViT tagger
  v3 (SmilingWolf) via `cv2.dnn`; optional SAM2 (anime-instance-sam) via onnxruntime.
```
