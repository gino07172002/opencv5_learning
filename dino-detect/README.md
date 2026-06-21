# DINO Detect — one-shot detection by image example (CPU-only, OpenCV 5)

Give it an **example image** (optionally a box around the thing you care about)
and a **target image**; it finds where the target contains regions that *look
like* the example — returning a similarity heatmap, a binary mask, bounding
boxes, and a one-line explanation.

**No text, no class list, no training, no PyTorch.** A single
[DINOv2](https://github.com/facebookresearch/dinov2) vision encoder runs entirely
through **OpenCV 5 `cv2.dnn`** on CPU. This is the "find things that look like
*this*" capability that CLIPSeg couldn't provide on this stack — see
[why DINOv2](#why-dinov2-not-clipseg).

![match overlay](docs/example_match_overlay.png)

```
Example: "food_4.jpg" (whole image)
Target : "food_1.jpg"
matched the example: peak cosine 0.53, coverage 26.7%, 2 region(s), centroid (0.63, 0.58)
```

Above, a food example highlights the food (toast + spread) in the target while
the plate and table stay un-tinted — color reflects *absolute* cosine, so only
genuinely similar regions light up.

This is the same "compare embeddings by cosine" idea as the sibling
[clip-search](../clip-search) project, but at the **patch level**: DINOv2 emits
one feature vector per image patch, so the comparison becomes a spatial map.

> ### ⚠️ Pick the right tool: "looks like" vs "is a"
>
> DINOv2 matches **visual appearance**, not semantic category. It's great for
> *"find more of **this specific thing**"* — the same cat, the same product, the
> same fabric/texture. It is **not** the tool for *"find **all dogs** regardless
> of breed"*: a Yorkshire-terrier example scores only ~0.47 on a poodle (and can
> lose to a similar-textured cushion nearby), because the two breeds simply look
> different.
>
> **For category/semantic detection, use [clipseg-detect](../clipseg-detect)
> instead** — text prompt `"a dog"` scores **0.98–0.99** on both a poodle and a
> Yorkie. Rule of thumb:
>
> | You want… | Use | How |
> |-----------|-----|-----|
> | find all *X* (any instance of a category) | **clipseg-detect** | `detect.py img "a dog"` |
> | find things that look like *this example* | **dino-detect** (here) | `match.py --example x.jpg --target img` |
> | search a folder by image/text | **clip-search** | `app.py search ...` |

---

## 1. Requirements

- **OpenCV 5** with the DNN module (local build at `D:\opencv5`). Override with
  `DINODET_OPENCV_ROOT` (or `CLIPSEARCH_OPENCV_ROOT`), or `pip install opencv-python`.
- Python 3.10+, `numpy`.
- `huggingface_hub` only to download the model.

```bash
pip install -r requirements.txt
python -c "from dinodet.cv_loader import cv2; print(cv2.__version__)"   # 5.0.0
```

## 2. Get the model

```bash
pip install -U huggingface_hub
python tools/download_model.py            # dinov2-small  (~88 MB, fast on CPU)
python tools/download_model.py --size base   # bigger, stronger features
```

## 3. Usage

```bash
# whole example image as the reference
python match.py --example dog.jpg --target scene.jpg

# restrict the reference to a box in the example (x,y,w,h in original pixels) --
# strongly recommended: it keeps background out of the reference
python match.py --example dog.jpg --example-box 180,110,180,200 --target scene.jpg

# tune the cutoff / print only the explanation
python match.py --example dog.jpg --target scene.jpg --threshold 0.4 --no-save
```

Outputs in `outputs/`: `<example>__in__<target>_overlay.png` (heatmap + boxes)
and `..._mask.png`.

### What you get

| Question | Output |
|----------|--------|
| **Is something like the example here?** | `matched...` vs `no region matches...` + peak cosine |
| **Where?** | binary **mask** + **bounding boxes** on the overlay |
| **Why?** | similarity **heatmap** (red = most like the example) |

### Tips on the threshold

DINOv2 patch cosines run **lower** than CLIP's image/text cosines — a strong
match is often ~0.45–0.55, background ~0.1. The default cutoff is **0.35**.
Negative example: a dog reference scores peak **0.08** on a city photo (correctly
"not found"), vs **0.47** on another dog. Use `--example-box` to sharpen the
reference; a whole-image reference gets diluted by background (e.g. a dog on
grass scores lower because the grass is averaged in).

---

## 4. Why DINOv2, not CLIPSeg

[clipseg-detect](../clipseg-detect) does **text**-prompted segmentation well, but
"detect by image example" needs a *visual* condition. CLIPSeg's image-prompt
branch isn't in the available ONNX export, and its decoder condition lives in a
private 512-D space that an external CLIP image embedding doesn't align with
(measured cosine ≈ 0.002 — see clipseg-detect's roadmap). DINOv2 sidesteps all of
that: it's a plain vision encoder whose patch features compare directly by cosine,
so example-based matching needs no condition alignment and no graph surgery —
just one `cv2.dnn` forward per image.

Trade-off: DINOv2 features are **label-free** — they tell you "this looks like
the example", not "this is a dog". For example-based search that's exactly right.
Resolution is patch-level (a 16×16 grid for the 224 crop), so masks are coarser
than CLIPSeg's 352×352.

---

## 5. Architecture

```
match.py                     CLI: --example [--example-box] --target
dinodet/
  cv_loader.py               Imports cv2 from the local OpenCV 5 build
  encoder.py                 DINOv2 forward -> (CLS, patch grid) features
  matcher.py                 reference vector -> cosine map -> mask/boxes/overlay
  config.py                  Default asset paths (env-overridable)
tools/
  download_model.py          Fetch DINOv2 ONNX from Hugging Face
```

### Pipeline

1. **Preprocess** (per `preprocessor_config.json`): resize shortest side to 256
   (bicubic), center-crop 224, BGR→RGB, scale to `[0,1]`, ImageNet mean/std.
2. **Encode** both images with DINOv2 → `last_hidden_state [1, 1+G*G, 384]`
   (token 0 = CLS, rest = a `G×G` patch grid; `G=16`).
3. **Reference vector**: average the example's patch features — over a box if
   given (mapped into the patch grid), else the whole image — and L2-normalize.
4. **Match**: cosine of each target patch against the reference → `G×G` map,
   upsampled to the target size.
5. **Threshold** → mask; connected components → boxes; colormap → heatmap overlay;
   peak/coverage/centroid → explanation.

### Notes

- CPU only. The OpenCV 5 graph engine's "Targets are not supported..." message on
  target selection is harmless.
- Model: `onnx-community/dinov2-small` (DINOv2 ViT-S/14, 384-D features).
  `--size base/large` for stronger (slower) features.
```
