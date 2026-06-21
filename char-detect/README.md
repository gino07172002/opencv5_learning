# Char Detect — find a specific anime character by example (CPU-only)

Register a specific anime character (or prop) from one or more example images
under a name, then **find that same character in new images** — across pose,
outfit, and art-style changes. Identity matching uses **CCIP**
(`deepghs/ccip`, an anime character-identity model); localization in new images
reuses a YOLOv8 face/person detector.

No PyTorch. CPU-only.

> **Engine note.** Every sibling project runs inference through OpenCV `cv2.dnn`.
> CCIP is the one exception: its **caformer LayerNorm isn't supported by cv2.dnn
> 5.0.0** (it loads but fails at forward). So the character embedder runs on CPU
> via **onnxruntime** — still no PyTorch. The detector still uses cv2.dnn.

## How it works

```
register:  example image --(face detect, +hair)--> crop --(CCIP)--> 768-d identity feature
           several examples per name accumulate in a .npz library
find:      new image --(face detect)--> each crop --(CCIP)--> feature
           --> nearest registered character; match if distance < threshold (~0.178)
```

CCIP works best on **face crops** (the cleanest identity cue). Full-body crops in
crowded / interleaved art get contaminated by neighbors and lose discrimination
(measured: two different characters scored 0.127 — a false "same" — from body
crops, but >0.18 from face crops). So both register and find use face crops
(expanded to include hair).

## 1. Requirements

- **OpenCV 5** (local build `D:\opencv5`; override `CHARDET_OPENCV_ROOT`).
- **onnxruntime** (CPU) — for CCIP.
- Python 3.10+, `numpy`, `huggingface_hub` (download only).

```bash
pip install -r requirements.txt
```

## 2. Get the models

```bash
pip install -U huggingface_hub onnxruntime
python tools/download_model.py        # CCIP feat + metrics
# The face/person detector is shared with anime-gender-detect:
(cd ../anime-gender-detect && python tools/download_models.py)
```

## 3. Usage

```bash
# register a character (face auto-detected if no region given)
python register.py add Alice ref1.jpg
python register.py add Alice ref2.jpg --box 120,40,300,500   # or restrict to a box
python register.py add Alice ref3.jpg --mask ref3_mask.png   # or a mask PNG
python register.py list
python register.py remove Alice

# find a registered character in new images
python find.py scene.jpg --character Alice      # box + label + JSON
python find.py scene.jpg                         # label every face with its best match
python find.py folder/ --batch --character Alice
```

Outputs in `outputs/`: `<name>_find.png` (green=match, gray=no-match, with the
matched name + distance) and `<name>_find.json` (per-instance box, match name,
distance, is_match, threshold).

### Tips

- **Add several examples** per character (different poses/scenes) — matching uses
  the nearest example, so coverage improves robustness a lot.
- The decision **threshold** comes from the model's `metrics.json` (≈0.178). Lower
  it to be stricter, raise it to be more lenient (CLI reads it from the library).
- **Props / non-character objects**: CCIP is trained on characters; for arbitrary
  props use the sibling [dino-detect](../dino-detect) (appearance matching) or
  register a box/mask and accept it's character-tuned.

## 4. Architecture

```
register.py / find.py        CLIs (register library / find in new images)
chardet/
  cv_loader.py               cv2 from the local OpenCV 5 build
  detector.py                YOLOv8 face/person detector (cv2.dnn) + expand_face
  embedder.py                CCIP identity feature (onnxruntime, CPU)
  library.py                 named example-feature sets, .npz, threshold matching
  config.py                  default asset paths (env-overridable)
tools/
  download_model.py          fetch CCIP from Hugging Face
```

### Notes / limits (honest)

- **Same-character matching needs decent crops.** Tightly interleaved bodies and
  faceless crops reduce accuracy; face crops are used to mitigate this.
- AI-generated one-off images may render the "same" character slightly
  differently each time, pushing distance above threshold. Real recurring
  characters (same CG set / official art) match well — CCIP was verified at
  dist≈0.12 on a genuine cross-image same-character pair.
- Model: `deepghs/ccip` caformer-24 (F1 ≈ 0.92, threshold ≈ 0.178), onnxruntime.
```
