# CLIPSeg Detect — open-vocabulary, mask-based, explainable detection (CPU-only, OpenCV 5)

Give it an **image** and a **free-text prompt**; it tells you **whether** the thing
is there, **where** it is (pixel mask + bounding boxes), and **why** (a heatmap of
how strongly each pixel matches your words) — with a one-line explanation.

No fixed class list, no training, **no PyTorch**. A single
[CLIPSeg](https://huggingface.co/CIDAS/clipseg-rd64-refined) ONNX model runs
entirely through **OpenCV 5 `cv2.dnn`** on CPU.

![dog overlay](docs/example_dog_overlay.png)

```
detected "a dog": confidence 0.98, coverage 26.3%, 1 region(s), centroid (0.58, 0.45)
```

This is the same "text ↔ image embedding" idea as the sibling
[clip-search](../clip-search) project, taken one dimension further: instead of
*one vector per image*, CLIPSeg produces *one score per pixel*, so the match
becomes a spatial heatmap you can threshold into a mask.

---

## 1. Requirements

- **OpenCV 5** with the DNN module (local build at `D:\opencv5`, same as
  clip-search). Override with `CLIPSEG_OPENCV_ROOT` (or `CLIPSEARCH_OPENCV_ROOT`),
  or `pip install opencv-python`.
- Python 3.10+, `numpy`.
- `huggingface_hub` only to download the model.

```bash
pip install -r requirements.txt
python -c "from clipsegdet.cv_loader import cv2; print(cv2.__version__)"   # 5.0.0
```

## 2. Get the model

```bash
pip install -U huggingface_hub
python tools/download_model.py        # -> models/clipseg.onnx (545 MB) + tokenizer
```

> **Use the full-precision model.** The quantized variants
> (`model_quantized.onnx`, `model_uint8.onnx`, …) rely on ONNX ops that OpenCV's
> `cv2.dnn` cannot load (`DynamicQuantizeLinear`). The downloader picks the
> loadable one for you.

## 3. Usage

```bash
# single prompt -> overlay + mask + explanation
python detect.py image.jpg "a dog"

# several prompts at once (each gets its own overlay/mask + explanation line)
python detect.py image.jpg "a dog" "a cat" "a car"

# multi-object detection: mutually-exclusive labeled regions + JSON
python detect.py image.jpg "a sofa" "a piano" "a table" "a carpet" --multi

# custom object set from a JSON file (a reusable class list)
python detect.py image.jpg --classes classsets/furniture.json --multi

# tune the mask cutoff, or just print explanations
python detect.py image.jpg "a person" --threshold 0.4
python detect.py image.jpg "a person" --no-save
```

### Multi-object detection (`--multi`)

Detects several prompts at once with **mutually-exclusive** masks: each pixel is
assigned to the single best-matching prompt (argmax) above the threshold, so
regions don't overlap. Outputs a colored, labeled overlay plus a JSON summary.

![multi-object](docs/example_multi_object.png)

```
Multi-object detection over 5 prompts:
  "a sofa":   9.1% of image, peak 0.97, 1 region(s)
  "a piano":   5.8% of image, peak 0.82, 1 region(s)
  "a table":   5.6% of image, peak 0.92, 1 region(s)
  "a carpet":  16.3% of image, peak 0.84, 2 region(s)
  "a painting on the wall":   9.9% of image, peak 0.82, 1 region(s)
  [background/unclaimed]: 53.3%
```

The JSON (`<image>_multi.json`) gives per-object `found`, `peak_confidence`,
`coverage`, and every bounding box `{x, y, w, h}` — ready to consume downstream.

### Custom object sets (`--classes`)

Any free-text prompt is a "class" — no training, no fixed label list. For a set
you reuse, put the prompts in a JSON array and pass `--classes`:

```json
["a sofa", "a piano", "a table", "a chair", "a carpet", "a lamp", "a window",
 "a painting on the wall"]
```

Prompts can be **descriptive and compositional**, not just nouns — e.g.
`"the white cloth on the sofa"`, `"dried flowers in a vase"`,
`"a round decorative rug"` all localize correctly. Positional prompts and
`--classes` can be combined.

> **Detecting by image example (one-shot)** — i.e. "find things that look like
> *this* example photo" rather than by words — is a different capability. See
> [Roadmap](#6-roadmap-detect-by-image-example) below; it's been scoped and is
> feasible but needs an extra ONNX step.

Outputs land in `outputs/` (override with `--out-dir`):
`<image>_<prompt>_overlay.png`, `<image>_<prompt>_mask.png`, and for `--compete`,
`<image>_compete.png`.

### What you get

| Question | Output |
|----------|--------|
| **Is it there?** | `detected ...` vs `not found` + a confidence score |
| **Where?** | binary **mask** PNG + **bounding boxes** drawn on the overlay |
| **Why?** | **heatmap** overlay (red = strong match) — the model's own explanation |
| **Which of several?** | `--compete` per-pixel argmax across prompts |

Example (multi-prompt on a dog photo):

```
detected "a dog": confidence 0.98, coverage 26.3%, 1 region(s), centroid (0.58, 0.45)
detected "a cat": confidence 0.96, coverage 28.8%, 1 region(s), centroid (0.56, 0.46)
"a car": not found (max confidence 0.00 < threshold 0.50)
```

Note "a cat" also fires on a dog photo: a *single* prompt only measures
"how much does this look like X". To **disambiguate**, let prompts compete —
`--compete` assigns each pixel to its best prompt, and the correct one dominates
(e.g. on a pizza photo, `"pizza"` owns 97% of the pixels vs `"vegetables"`/`"a plate"`).
This is the same argmax-across-prompts trick clip-search uses for zero-shot
classification.

---

## 6. Roadmap: detect-by-image-example

Goal: give the detector an **example image** of a thing the model was never
trained on, and have it find similar regions in a target image (one-shot /
visual-prompt detection) — no words needed.

**Feasibility (explored, confirmed possible):** CLIPSeg conditions its decoder on
a single **512-D vector** via a FiLM layer (`/decoder/film_mul`, weight shape
`(512, 128)`). Today that vector comes from the text branch, but **512-D is
exactly the CLIP ViT-B image-embedding size** — the same vector the sibling
[clip-search](../clip-search) project already produces from an image
(`clip_image_encoder.onnx`). So an example image → CLIP image embedding → inject
as the condition is mathematically the right shape.

**The catch:** `cv2.dnn` can only feed a model's *declared inputs* — it can't
inject a vector at an internal layer. Realizing this needs one ONNX graph edit:
split CLIPSeg at the FiLM boundary into a "condition → mask" subgraph whose input
is the 512-D vector, then drive it with either the text branch (as now) or a CLIP
image embedding. That's an offline `onnx`-tooling step, not an inference-time
dependency, so it stays CPU-only and PyTorch-free at runtime.

Status: **scoped, not yet built.** The pieces (CLIPSeg decoder + clip-search
image encoder) are in place; what remains is the graph split.

---

## 4. Architecture

```
detect.py                    CLI: detect / multi-prompt / --compete
clipsegdet/
  cv_loader.py               Imports cv2 from the local OpenCV 5 build
  tokenizer.py               Self-contained CLIP BPE tokenizer (vocab.json + merges.txt)
  detector.py                Preprocess + cv2.dnn forward -> heatmap -> mask/boxes/overlay
  config.py                  Default asset paths (env-overridable)
tools/
  download_model.py          Fetch CLIPSeg ONNX + tokenizer from Hugging Face
```

### Pipeline

1. **Preprocess** (per `preprocessor_config.json`): resize to **352×352** (no
   crop), BGR→RGB, scale to `[0,1]`, normalize with **ImageNet** mean/std → NCHW.
2. **Tokenize** the prompt with the CLIP BPE tokenizer → `input_ids` +
   `attention_mask` (both `[1,77]` int32).
3. **Inference** through `cv2.dnn` (CPU): inputs `pixel_values`, `input_ids`,
   `attention_mask` → output `logits` `[352,352]`.
4. **Sigmoid** → per-pixel probability; **upsample** to the original image size.
5. **Threshold** → boolean mask; connected components → bounding boxes;
   colormap blend → heatmap overlay; mask statistics → explanation.

### Notes / known limits

- **CPU only.** The OpenCV 5 graph engine prints
  `Targets are not supported by the new graph engine for now` on target
  selection — harmless.
- `cv2.dnn` does not consume the `attention_mask` input (it's treated as
  constant). In practice this is fine: CLIP prompts are short and the result is
  driven by `input_ids` + `pixel_values`.
- Single-prompt scores are absolute ("how X-like"), not comparative — use
  `--compete` when you need to choose between candidates.
- Model: `Xenova/clipseg-rd64-refined` (CLIPSeg, ViT-B/16 backbone, 352 input).
```
