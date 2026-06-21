# Model and Data Paths

Large model files, generated outputs, local samples, and datasets are intentionally
not committed to this repository. Download them after cloning by running the
project-specific commands below.

Most paths are relative to the repository root.

## Common Runtime Dependency

Several projects load OpenCV 5 from a local build. The default path in code is:

```text
D:\opencv5
```

Set the project-specific environment variables documented in each README if your
OpenCV build or model files live elsewhere.

## Model Downloads

| Project | Download command | Expected files |
| --- | --- | --- |
| `clip-search` | `cd clip-search && python tools/download_models.py` | `clip-search/models/clip_image_encoder.onnx`, `clip-search/models/clip_text_encoder.onnx`, `clip-search/models/vocab.json`, `clip-search/models/merges.txt`, `clip-search/models/bpe_simple_vocab_16e6.txt.gz` |
| `clipseg-detect` | `cd clipseg-detect && python tools/download_model.py` | `clipseg-detect/models/clipseg.onnx`, `clipseg-detect/models/vocab.json`, `clipseg-detect/models/merges.txt` |
| `dino-detect` | `cd dino-detect && python tools/download_model.py` | `dino-detect/models/dinov2_small.onnx` |
| `anime-seg-detect` | `cd anime-seg-detect && python tools/download_model.py` | `anime-seg-detect/models/isnetis.onnx` |
| `anime-gender-detect` | `cd anime-gender-detect && python tools/download_models.py` | `anime-gender-detect/models/person_detect.onnx`, `anime-gender-detect/models/face_detect.onnx`, `anime-gender-detect/models/wd_tagger.onnx`, `anime-gender-detect/models/wd_tags.csv` |
| `anime-instance-sam` | `cd anime-instance-sam && python tools/download_models.py` | `anime-instance-sam/models/sam2_encoder.onnx`, `anime-instance-sam/models/sam2_decoder.onnx` |
| `char-detect` | `cd char-detect && python tools/download_model.py` | `char-detect/models/ccip_feat.onnx`, `char-detect/models/ccip_metrics.json` |
| `birefnet-bg` | `cd birefnet-bg && python tools/download_model.py` | `birefnet-bg/models/birefnet_lite.onnx` |
| `birefnet-bg` cartoon/anime variant | `cd birefnet-bg && python tools/download_model.py --variant toonout` | `birefnet-bg/models/birefnet_toonout.onnx` |
| `godot-character-demo` | `cd godot-character-demo && python tools/download_lama_model.py` | `godot-character-demo/models/lama_fp32.onnx` |
| `godot-character-demo-codex` | `cd godot-character-demo-codex && python tools/download_lama_model.py` | `godot-character-demo-codex/models/lama_fp32.onnx` |
| `godot-character-demo-codex-redo` | `cd godot-character-demo-codex-redo && python tools/download_lama_model.py` | `godot-character-demo-codex-redo/models/lama_fp32.onnx` |

## Shared Model Assumptions

- `anime-cutout-studio` reuses sibling project models:
  - SAM2 from `anime-instance-sam/models/`
  - person/face/gender models from `anime-gender-detect/models/`
  - foreground matte from `anime-seg-detect/models/isnetis.onnx`
  - CLIPSeg from `clipseg-detect/models/`
  - LaMa from `godot-character-demo/models/lama_fp32.onnx`
- `anime-instance-sam` also reuses person/face detectors from
  `anime-gender-detect/models/` and the matte model from
  `anime-seg-detect/models/`.
- `char-detect` reuses face/person detectors from
  `anime-gender-detect/models/`.
- `aoi-defect` uses the DINOv2 model from `dino-detect/models/`.

## Optional Data Downloads

| Project | Download command | Expected local path |
| --- | --- | --- |
| `aoi-defect` | `cd aoi-defect && python tools/download_data.py` | `aoi-defect/data/capsule/` |
| `clip-search` demo gallery | `cd clip-search && python tools/download_gallery.py --out gallery` | `clip-search/gallery/` |

Generated folders such as `outputs/`, `samples/`, `gallery/`, `photos/`,
`captures/`, and `qa/` are ignored by Git. Recreate them locally by running the
tools described in each project README.
