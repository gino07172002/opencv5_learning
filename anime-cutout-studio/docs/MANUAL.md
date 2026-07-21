# Anime Cutout Studio — User Manual

A walkthrough of the interactive workflow, using the bundled sample
[`dryad.jpg`](../dryad.jpg) — a forest scene with an **overlapping male druid and
female dryad**, exactly the "whose limb is whose" case this tool is built for.

Every screenshot below is the real application running on that image.

> **Before you start** — install and fetch the models once (see the
> [README](../README.md)):
>
> ```bash
> pip install -r requirements.txt
> python tools/download_models.py     # ~1.7 GB, one time
> python run.py
> ```

---

## 1. The window

When the studio opens, the toolbar runs across the top (**Open…**, **Auto
separate**, the **Cut / Inpaint / Brush** mode toggle, **Save cutout**, …). The
left column is the **Layers / workspaces** switcher, the **Characters** list, and
the **Cut / Split** panel. The large dark area on the right is the canvas.

![Empty studio window](manual/01-open.png)

---

## 2. Open an image

Click **Open…** and choose your picture (here, `dryad.jpg`). It fills the canvas.
Nothing is separated yet — the whole image is one flat picture.

![Image loaded into the canvas](manual/02-loaded.png)

---

## 3. Auto separate

Click **Auto separate**. SAM2 finds each person, gives each its own mask, and the
WD tagger labels every character **male** or **female**. The overlay is colour-coded:

- **Blue = male** — here the druid on the left,
- **Pink = female** — the dryad on the right.

Instances stay **separate** (they are not merged by gender), and the masks are kept
mutually exclusive per-pixel, so the two bodies never share a pixel even where they
overlap.

![After Auto separate: blue male, pink female overlay](manual/03-separated.png)

> First run loads the models and takes ~10 s; after that each action is fast.
> Work runs on a background thread, so the window stays responsive.

---

## 4. Pick a character and correct the mask

Click a character in the list (or click it on the canvas) to select it. The
**Cut / Split** panel then shows **Target: #<n>** for the selected character — below,
`#2`, the dryad.

Where the automatic split is wrong (a neighbour's limb bleeding in), fix it with a
click or two:

- **Left-click** a spot → "this **is** the selected character" (a green positive point),
- **Right-click** a spot → "this is **not**" (a red ✗ negative point — it pushes the
  mask off the neighbour).

The mask re-runs instantly after each click. To remove a correction point, use
**Delete point** then click near it (or hold **Shift** and click near it).

![Character #2 selected, with a correction point](manual/04-selected.png)

---

## 5. Inpaint occluded regions (optional)

If a character is missing a piece because another body covered it:

1. Switch the mode toggle to **Inpaint**.
2. Set a **Brush** size and paint (drag) over the missing area.
3. Click **Inpaint fill** — LaMa reconstructs plausible texture there.

Inpaint is *context-fill, not generation*: it's best for small/medium occluded
patches, not for redrawing a whole limb. The fill is baked into the working image,
so re-run **Auto separate** if you want the masks to follow the new pixels.

---

## 6. Save your work

| Button | Writes |
|--------|--------|
| **Save cutout** | the selected character as a transparent PNG |
| **Save image** | the full (possibly inpainted) image |
| **Save project** | one `.acstudio` file with the edited image, characters, names, boxes, correction points, and paint mask — reopen it later with **Open project** |

---

## Tips & honest limits

- **Interpenetrating limbs** (an arm wrapped around another body) are exactly why
  this is interactive — a couple of negative clicks fix what the automatic split
  gets wrong; a perfect one-shot result isn't expected.
- **Text prompts** — the text box has two uses: *find* an existing instance by
  description (`the woman in red`), or *cut a new object* by typing anything
  (`a sword`, `a crown`) and letting CLIPSeg + SAM2 carve it out.
- **Speed** — SAM2 encode is a few seconds per image (once); each correction click
  is a fast decode. LaMa inpaint is ~tens of seconds per fill on CPU.
- All CPU, no PyTorch at runtime.

See the [README](../README.md) for install details and the
[NOTICE](../NOTICE) for model sources and licenses.
