# CLIP Image Search (CPU-only, OpenCV 5)

A small, modular image-search tool built on **OpenCV 5 `cv2.dnn`** for CPU-only
CLIP inference. **No PyTorch at runtime** — ONNX models are executed entirely
through OpenCV's DNN module.

Features:

- Build an image embedding **index** with a `.npz` cache.
- **Search by image** (find visually similar images).
- **Search by text** (natural-language → image), using the CLIP text encoder.
- **Cosine similarity** ranking (embeddings are L2-normalized).
- Clean module boundaries; text search degrades gracefully if its assets are absent.

Model: [`Xenova/clip-vit-base-patch32`](https://huggingface.co/Xenova/clip-vit-base-patch32)
(CLIP ViT-B/32, ONNX exports of the separate vision & text encoders).

---

## 1. Requirements

- **OpenCV 5** build providing `cv2` with the DNN module. This project expects a
  local build at `D:\opencv5` (the prebuilt `cv2` package under
  `opencv\build\python\cv2`). Override the root with the
  `CLIPSEARCH_OPENCV_ROOT` environment variable, or `pip install opencv-python`
  to use a wheel instead.
- Python 3.10+ with `numpy`.
- `huggingface_hub` *only* to download model assets (not needed at search time).

```bash
pip install -r requirements.txt
```

Verify OpenCV loads:

```bash
python -c "from clipsearch.cv_loader import cv2; print(cv2.__version__)"
# -> 5.0.0
```

---

## 2. Get the models

Downloads the vision/text ONNX encoders and tokenizer files into `models/`:

```bash
pip install -U huggingface_hub
python tools/download_models.py               # full precision (≈352MB + 254MB)
# CPU too slow? Use smaller quantized models:
python tools/download_models.py --quantized    # ≈89MB + 65MB
python tools/download_models.py --uint8         # ≈89MB + 64MB
```

This produces:

```
models/
  clip_image_encoder.onnx   # <- onnx/vision_model.onnx
  clip_text_encoder.onnx    # <- onnx/text_model.onnx
  vocab.json                # tokenizer
  merges.txt                # tokenizer
  preprocessor_config.json
  tokenizer_config.json
```

Manual download alternative (huggingface-cli):

```bash
huggingface-cli download Xenova/clip-vit-base-patch32 \
  onnx/vision_model.onnx onnx/text_model.onnx vocab.json merges.txt \
  --local-dir models
# then rename the two onnx files to clip_image_encoder.onnx / clip_text_encoder.onnx
# (or point --image-model / --text-model at their actual paths)
```

---

## 3. Usage

### Build the index

```bash
python app.py index ./images
```

Recursively encodes every image under `./images` and writes
`image_index.npz`. Re-running reuses cached embeddings for unchanged paths; pass
`--rebuild` to re-encode everything.

### Search by image

```bash
python app.py search-by-image query.jpg --topk 5
```

### Search by text

```bash
python app.py search "a dog on grass" --topk 5
```

Output is ranked by cosine similarity (1.0 = identical direction):

```
Top 5 matches for text: "a red color"

1. 0.3044  D:\opencvTest\images\red.png
2. 0.2513  D:\opencvTest\images\green.png
...
```

### Common options

| Flag | Commands | Meaning |
|------|----------|---------|
| `--index PATH` | all | Path to the `.npz` index cache (default `image_index.npz`). |
| `--topk N` | search* | Number of results (default 5). |
| `--image-model PATH` | index, search-by-image | CLIP image encoder ONNX. |
| `--text-model PATH` | search | CLIP text encoder ONNX. |
| `--vocab` / `--merges` | search | Tokenizer assets (HF format). |
| `--rebuild` | index | Ignore the cache and re-encode all images. |

Environment overrides: `CLIPSEARCH_OPENCV_ROOT`, `CLIPSEARCH_IMAGE_MODEL`,
`CLIPSEARCH_TEXT_MODEL`, `CLIPSEARCH_VOCAB`, `CLIPSEARCH_MERGES`,
`CLIPSEARCH_INDEX`.

---

## 4. Architecture

```
app.py                      CLI entry point (index / search-by-image / search)
clipsearch/
  cv_loader.py              Locates & imports cv2 from the local OpenCV 5 build
  image_encoder.py          Preprocessing + cv2.dnn image inference (pixel_values -> image_embeds)
  text_encoder.py           BPE tokenizer + cv2.dnn text inference (input_ids -> text_embeds)
  index.py                  ImageIndex: build, .npz save/load, cosine search
  config.py                 Default asset paths (env-overridable)
tools/
  download_models.py        Fetch ONNX + tokenizer from Hugging Face
  download_gallery.py       Fetch the 30-image / 6-class demo gallery
  classify_demo.py          Zero-shot classification + accuracy over a labeled gallery
  export_clip_onnx.py       (Optional) re-export CLIP to ONNX from a torch env
  make_dummy_onnx.py        Test fixture: a tiny CLIP-shaped ONNX for offline pipeline tests
```

### Pipeline details

- **Preprocessing** (matches `preprocessor_config.json`): resize shortest side to
  224 (bicubic) → center-crop 224×224 → BGR→RGB → scale to `[0,1]` → normalize
  with CLIP mean/std → NCHW float32.
- **Inference**: `cv2.dnn.readNetFromONNX`, backend `DNN_BACKEND_OPENCV`, target
  `DNN_TARGET_CPU`.
- **Embeddings** are L2-normalized, so cosine similarity is a plain dot product.
- **Tokenizer**: a dependency-free port of the CLIP BPE tokenizer. Loads HF
  `vocab.json` + `merges.txt` (shipped by this repo) or the OpenAI gzip vocab.
  Verified against reference token ids (`"a diagram"` → `[49406, 320, 22697, 49407]`).

### Text-search interface (graceful degradation)

`search` works even if text assets are missing: `load_text_encoder(...)` returns
`None` and the CLI prints what's needed, exits non-zero, and leaves image search
fully functional. The `ClipTextEncoder.encode_text(text) -> np.ndarray` interface
is stable regardless of backend, so adding/swapping a text model requires no
caller changes.

---

## 5. Offline pipeline test (no model download)

To exercise indexing/caching/search without the real (large) models:

```bash
python tools/make_dummy_onnx.py --out models/clip_image_encoder.onnx
python app.py index ./images
python app.py search-by-image query.jpg --topk 5
```

The dummy model is a deterministic random projection — *not* semantically
meaningful, but it validates the full I/O path (preprocess → cv2.dnn → npz →
cosine ranking).

---

## 6. Classification demo (30 images, 6 classes)

A reproducible end-to-end demo over a labeled gallery: 5 images each of
**dog, cat, mountain, city, food, beach**. Filenames are `<class>_<n>.jpg`, so
the class is the ground-truth label.

```bash
# 1. fetch the gallery (free keyword-based sources; re-run to retry any failures)
python tools/download_gallery.py --out gallery

# 2. index it
python app.py index ./gallery --index gallery_index.npz

# 3. text search per class + zero-shot accuracy
python tools/classify_demo.py --gallery gallery --index gallery_index.npz
```

`classify_demo.py` does two things:

1. **Text search** — one natural-language prompt per class, printing the top-k
   with a `[✓]` when the hit's class matches the query.
2. **Zero-shot classification** — every image is matched (cosine) against all six
   class prompts and assigned the best one; reports overall and per-class accuracy.

Sample run (full-precision Xenova CLIP ViT-B/32, CPU):

```
"a photo of a city skyline"
  1. [✓] 0.3053  city_2.jpg
  2. [✓] 0.2816  city_3.jpg
  3. [✓] 0.2253  city_1.jpg
...
零樣本分類 (每張圖 → 最相似的類別 prompt)
整體準確率: 30/30 = 100.0%
  dog 5/5 · cat 5/5 · mountain 5/5 · city 5/5 · food 5/5 · beach 5/5
```

Note: classification uses **image content**, not filenames — a few atypical shots
in the free gallery (e.g. a statue under "city", a sunset over water under
"mountain") are still classified correctly, which is the point. A labeled contact
sheet is saved at [docs/gallery_contact_sheet.jpg](docs/gallery_contact_sheet.jpg).

> The exact photos vary per download (keyword endpoints, not fixed files), so
> accuracy may differ slightly run to run; the demo is about the pipeline, not a
> fixed benchmark.

---

## Notes

- CPU-only by design. The new OpenCV 5 graph engine may print
  `Targets are not supported by the new graph engine for now` when selecting the
  CPU target — this is informational and safe to ignore.
- Supported image types: `.jpg .jpeg .png .bmp .webp .tif .tiff`.
```
