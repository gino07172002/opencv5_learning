# OpenCV 5 CLIP/DINO toolkit (CPU-only, no PyTorch)

Self-contained projects for image understanding & inspection, CPU-only and
**no PyTorch at runtime**. Most run inference through **OpenCV 5 `cv2.dnn`**
(models load from a local OpenCV 5 build, default `D:\opencv5`); two projects
whose transformer backbones cv2.dnn can't run correctly use **onnxruntime**
instead (still CPU, still no PyTorch) — flagged in the table.

## Which one do I want?

| Goal | Project | Example |
|------|---------|---------|
| Search a folder of images by **text or by image** | [clip-search](clip-search) | `app.py search "a dog on grass"` |
| Detect/segment by **category** (open-vocabulary **text**) | [clipseg-detect](clipseg-detect) | `detect.py img.jpg "a dog"` |
| Detect by **image example** ("find things that look like *this*") | [dino-detect](dino-detect) | `match.py --example x.jpg --target img.jpg` |
| Cut **anime characters** from the background, fast (pixel mask) | [anime-seg-detect](anime-seg-detect) | `segment.py image.jpg --alpha` |
| **High-quality** background removal / alpha matte (BiRefNet, onnxruntime) | [birefnet-bg](birefnet-bg) | `removebg.py image.jpg --alpha` |
| Detect & label anime characters **male/female** | [anime-gender-detect](anime-gender-detect) | `detect_gender.py image.jpg --masks` |
| **Separate overlapping characters** into per-person masks (box-prompted SAM) | [anime-instance-sam](anime-instance-sam) | `separate_instances.py image.jpg` |
| **Interactive GUI** to cut overlapping characters + inpaint occluded parts | [anime-cutout-studio](anime-cutout-studio) | `python run.py` |
| Find a **specific anime character** by example (across pose/style) | [char-detect](char-detect) | `register.py add Alice ref.jpg` → `find.py scene.jpg --character Alice` |
| **Industrial AOI** surface-defect inspection (hybrid classic + DNN) | [aoi-defect](aoi-defect) | `inspect_part.py part.png` · `evaluate.py` |

### The key distinction: "is a" vs "looks like"

- **clipseg-detect** uses CLIP's **semantic** space: `"a dog"` finds *any* dog,
  any breed (≈0.98 on both a poodle and a Yorkie). Output: pixel heatmap → mask,
  multi-object (`--multi`), custom class sets (`--classes`).
- **dino-detect** uses DINOv2's **appearance** features: it finds regions that
  *look like* your example (same object/product/texture), not the same category.
  A Yorkie example scores only ~0.47 on a poodle. Use it for one-shot
  "find more of this", not for "find all dogs".

If you tried example-based matching and got weak/odd results across different
instances of a category, that's expected — switch to clipseg-detect with a text
prompt.

## Each project is independent

Every folder has its own `README.md`, `requirements.txt`, model downloader under
`tools/`, and `.gitignore`. Models are downloaded on demand (not committed). See
each project's README for setup and usage. For a single list of expected model
locations and download commands, see [MODEL_PATHS.md](MODEL_PATHS.md).

## Models used

| Project | Model | Notes |
|---------|-------|-------|
| clip-search | `Xenova/clip-vit-base-patch32` | separate image + text ONNX encoders |
| clipseg-detect | `Xenova/clipseg-rd64-refined` | full-precision `model.onnx` (quantized won't load in cv2.dnn) |
| dino-detect | `onnx-community/dinov2-small` | `--size base/large` for stronger features |
| anime-seg-detect | `skytnt/anime-seg` (`isnetis.onnx`) | ISNet anime matting; real-photo CLIP/CLIPSeg are weak on anime |
| anime-gender-detect | deepghs person+face YOLOv8 · `SmilingWolf/wd-vit-tagger-v3` | per-character male/female; face-first with body fallback |
| anime-instance-sam | `onnx-community/sam2-hiera-tiny` (encoder+decoder ONNX) · reuses person/face YOLOv8 + ISNet matte | box+face-prompted **instance** separation of overlapping characters; **SAM2 via onnxruntime** |
| char-detect | `deepghs/ccip` (caformer) · shared face detector | character identity by example; **CCIP via onnxruntime** (caformer breaks cv2.dnn) |
| aoi-defect | DINOv2 (shared) · MVTec AD dataset | industrial defect inspection; **hybrid [CLASSIC] imgproc + [OpenCV5-DNN]**, labeled throughout |
| birefnet-bg | `onnx-community/BiRefNet_lite-ONNX` (+ toonout) | high-quality bg removal; **BiRefNet via onnxruntime** (Swin backbone silently-wrong under cv2.dnn) |
