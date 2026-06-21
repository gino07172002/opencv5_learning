# Anime Seg Detect — anime character segmentation (CPU-only, OpenCV 5)

Cut anime / illustration **characters from the background** with a
pixel-accurate mask. Outputs a binary mask, a darkened-background cutout, and a
transparent **RGBA** PNG. No PyTorch — a single ISNet ONNX model runs entirely
through **OpenCV 5 `cv2.dnn`** on CPU.

| overlay (inspection) | cutout (background darkened) |
|---|---|
| ![overlay](docs/example_overlay.png) | ![cutout](docs/example_cutout.png) |

```
af6fd972.png: character foreground: coverage 67.8%, max prob 1.00
```

Why a dedicated model? The general CLIP/CLIPSeg used in the sibling
[clipseg-detect](../clipseg-detect) is trained on real photos and segments anime
characters poorly (blurry edges, can't tell `"anime"`). This project uses
**`skytnt/anime-seg`** (ISNet), trained for anime matting — clean edges down to
individual hair strands, at 1024×1024.

> **Scope:** this is the *character vs background* stage. It segments **all
> characters together** as one foreground — it does **not** separate individuals
> or genders. That (e.g. male vs female) is a planned next stage built on top of
> this mask. See [Roadmap](#roadmap).

---

## 1. Requirements

- **OpenCV 5** with the DNN module (local build at `D:\opencv5`). Override with
  `ANIMESEG_OPENCV_ROOT` (or `CLIPSEARCH_OPENCV_ROOT`), or `pip install opencv-python`.
- Python 3.10+, `numpy`.
- `huggingface_hub` only to download the model.

```bash
pip install -r requirements.txt
python -c "from animeseg.cv_loader import cv2; print(cv2.__version__)"   # 5.0.0
```

## 2. Get the model

```bash
pip install -U huggingface_hub
python tools/download_model.py            # models/isnetis.onnx (~176 MB)
```

## 3. Usage

```bash
python segment.py image.jpg               # -> _mask.png + _cutout.png
python segment.py image.jpg --alpha       # -> also _rgba.png (transparent bg)
python segment.py image.jpg --overlay     # -> also _overlay.png (green tint)
python segment.py folder/ --batch --alpha # every image in a folder
python segment.py image.jpg --threshold 0.6 --feather 5   # tune mask / soften edges
```

Outputs go to `outputs/` (override with `--out-dir`):

| File | What |
|------|------|
| `<name>_mask.png` | binary 0/255 character mask |
| `<name>_cutout.png` | character kept, background darkened |
| `<name>_rgba.png` | transparent-background RGBA (alpha = character prob) — with `--alpha` |
| `<name>_overlay.png` | green-tint inspection overlay — with `--overlay` |

Flags: `--threshold` (mask cutoff, default 0.5), `--feather N` (odd kernel to
soften edges, 0 = off), `--no-save` (print stats only).

---

## 4. Architecture

```
segment.py                   CLI: mask / cutout / --alpha / --overlay / --batch
animeseg/
  cv_loader.py               Imports cv2 from the local OpenCV 5 build
  segmenter.py               ISNet forward -> 1024 prob map -> mask/cutout/rgba
  config.py                  Default asset paths (env-overridable)
tools/
  download_model.py          Fetch the anime-seg ONNX from Hugging Face
```

### Pipeline

1. **Preprocess**: resize to 1024×1024 (area), BGR→RGB, scale to `[0,1]`, NCHW.
2. **Inference** through `cv2.dnn` (CPU): output `mask [1,1,1024,1024]` in `[0,1]`.
3. **Upsample** the probability map to the original size; optional edge feather.
4. **Render**: threshold → binary mask; `prob`-weighted darkening → cutout;
   `prob` → alpha channel → transparent RGBA.

### Notes

- CPU only. The OpenCV 5 graph engine's "Targets are not supported..." message is
  harmless.
- The soft probability is used directly for the RGBA alpha, so semi-transparent
  hair/edges blend naturally.
- Model: `skytnt/anime-seg` (`isnetis.onnx`, ISNet). Works on both anime and,
  loosely, stylized art; it is tuned for illustration, not real photos.

---

## Roadmap

- **Separate individuals**: split the foreground into per-character instances
  (connected components, or an anime person detector).
- **Male / female labeling**: classify each character region — needs an
  anime-domain gender cue (the general CLIP used elsewhere is weak on this).
- **Specific character / prop by example**: register an example + mask + name,
  then find it in new images (the register/query idea from the sibling projects).
```
