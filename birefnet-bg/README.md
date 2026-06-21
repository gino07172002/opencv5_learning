# BiRefNet BG — high-quality background removal (CPU, onnxruntime)

SOTA single-subject **background removal / alpha matting** with
[BiRefNet](https://github.com/ZhengPeng7/BiRefNet). Sharper edges (hair, fine
detail) than the ISNet in the sibling [anime-seg-detect](../anime-seg-detect),
for offline / quality-first use.

![cutout](docs/example_cutout.png)

```
fantasy.png: foreground: coverage 65.1%, max alpha 1.00
  -> outputs/fantasy_cutout.png  (+ rgba)  (+ mask)
```

## ⚠️ This is the toolkit's onnxruntime exception (read this)

Every other project here runs inference through **OpenCV 5 `cv2.dnn`**. BiRefNet
is the deliberate exception: its **Swin-transformer backbone runs *wrong* under
cv2.dnn** — OpenCV 5.0's engine loads and forwards it without error but produces
**garbage logits (~1e27) → an empty/incorrect matte** (a silent-wrong failure,
worse than a crash). Verified: the same ONNX gives correct output (logits ~±30)
on **onnxruntime**. So this tool uses onnxruntime for inference (CPU, still no
PyTorch); `cv2` is used only for image I/O. A **finiteness/magnitude guard**
rejects non-finite or absurd output rather than emit a bogus matte.

**When to use which:**

| Need | Use |
|------|-----|
| Fast anime character cutout, `cv2.dnn` | [anime-seg-detect](../anime-seg-detect) (ISNet, ~5 s) |
| Highest-quality cutout / alpha matte, offline | **this** (BiRefNet, ~30 s/image on CPU) |

## 1. Requirements

- **onnxruntime** (CPU) — inference.
- **OpenCV 5** — image I/O only (local build `D:\opencv5`; override
  `BIREFNET_OPENCV_ROOT`, or `pip install opencv-python`).
- Python 3.10+, `numpy`, `huggingface_hub` (download only).

```bash
pip install -r requirements.txt
```

## 2. Get the model

```bash
pip install -U huggingface_hub onnxruntime
python tools/download_model.py                 # BiRefNet_lite (default, general)
python tools/download_model.py --variant toonout   # anime/cartoon specialized
python tools/download_model.py --variant full      # general, larger/slower
```

## 3. Usage

```bash
python removebg.py image.jpg                # -> _mask.png + _cutout.png
python removebg.py image.jpg --alpha        # -> also _rgba.png (transparent bg)
python removebg.py folder/ --batch          # recurses; mirrors subdirs under --out-dir
python removebg.py image.jpg --threshold 0.6 --feather 5
python removebg.py image.jpg --model models/birefnet_toonout.onnx   # pick a variant
```

Outputs (`outputs/`): `<name>_mask.png` (0/255), `<name>_cutout.png` (bg
darkened), `<name>_rgba.png` (transparent, with `--alpha`). Exit code is nonzero
on unreadable input or write failure (batch returns 2 if any image failed).

## 4. Architecture

```
removebg.py                  CLI: mask / cutout / --alpha / --batch
birefnetbg/
  cv_loader.py               cv2 from the local OpenCV 5 build (I/O only)
  segmenter.py               BiRefNet via onnxruntime + finiteness guard
  config.py                  default model path (env-overridable)
tools/download_model.py      fetch lite / full / toonout ONNX
tests/test_regression.py     guard + renderer + CLI tests (real-model tests gated)
```

### Pipeline

1. Preprocess: resize 1024×1024, BGR→RGB, /255, ImageNet mean/std, NCHW.
2. Inference (onnxruntime, CPU) → logits → **finiteness/magnitude guard** →
   sigmoid → alpha, upsampled to original size (optional edge feather).
3. Render: threshold → mask; `alpha`-weighted darkening → cutout; `alpha` →
   RGBA alpha channel → transparent PNG.

### Notes

- CPU inference is slow (~30 s/image at 1024) — this is a quality/offline tool.
- Models: `onnx-community/BiRefNet_lite-ONNX` (default), `…/BiRefNet-ONNX`,
  `sprited/birefnet-toonout-onnx` (anime, ~974 MB).
- **`lite` is the recommended default even for anime.** Tested: on a busy
  multi-character anime scene, `toonout` gives softer alpha (max ~0.73, less crisp
  background removal) than `lite` (max 1.00) — it's tuned for a *single, clearly
  separated* cartoon subject, not crowded scenes. Try `toonout` for single-subject
  character art; otherwise prefer `lite`.
- Tests run without the model (guard/renderer/CLI); real-model tests self-skip
  if the ONNX isn't downloaded.
```
