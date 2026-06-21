#!/usr/bin/env python
"""Anime character gender detection (CPU-only, OpenCV 5 cv2.dnn, no PyTorch).

Detects each character and labels it male/female. Faces give the best cue; when a
character has no visible face (common in cropped / H-game art) it falls back to
the whole body and flags the result low-confidence.

Examples
--------
    python detect_gender.py image.jpg                 # labeled image + JSON
    python detect_gender.py image.jpg --masks         # also per-gender masks (uses anime-seg)
    python detect_gender.py folder/ --batch
    python detect_gender.py image.jpg --no-save       # print only
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from genderdet import config
from genderdet.cv_loader import cv2
from genderdet.detectors import YoloDetector
from genderdet.gender import GenderClassifier
from genderdet.pipeline import DetectResult, GenderPipeline

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
COLOR = {"female": (180, 105, 255), "male": (230, 160, 30), "unknown": (160, 160, 160)}


def render(img, res: DetectResult):
    out = img.copy()
    for c in res.characters:
        if c.source == "image":
            continue  # whole-image fallback: no box to draw
        col = COLOR.get(c.gender, COLOR["unknown"])
        x, y, w, h = c.box.x, c.box.y, c.box.w, c.box.h
        cv2.rectangle(out, (x, y), (x + w, y + h), col, 3)
        tag = {"female": "F", "male": "M", "unknown": "?"}[c.gender]
        label = f"{tag} {max(c.score.female, c.score.male):.2f}"
        if c.low_confidence:
            label += "?"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
        cv2.rectangle(out, (x, y - th - 8), (x + tw + 6, y), col, -1)
        cv2.putText(out, label, (x + 3, y - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                    (255, 255, 255), 2, cv2.LINE_AA)
    return out


def result_json(res: DetectResult) -> dict:
    h, w = res.image_shape
    return {
        "image_size": {"height": h, "width": w},
        "counts": res.counts(),
        "characters": [
            {
                "gender": c.gender,
                "source": c.source,
                "low_confidence": c.low_confidence,
                "female_score": round(c.score.female, 4),
                "male_score": round(c.score.male, 4),
                "box": {"x": c.box.x, "y": c.box.y, "w": c.box.w, "h": c.box.h},
            }
            for c in res.characters
        ],
    }


def per_gender_masks(img, res: DetectResult, seg_model: str):
    """Build a female mask and a male mask using anime-seg foreground ∩ boxes.

    Fallback method: each character is its rectangular person box ∩ the whole-
    image foreground. Where two person boxes overlap, the masks bleed into each
    other — use :func:`per_gender_masks_sam` when SAM2 is available.
    """
    from genderdet.detectors import Box  # noqa
    seg = cv2.dnn.readNetFromONNX(seg_model)
    h, w = img.shape[:2]
    r = cv2.resize(img, (1024, 1024), interpolation=cv2.INTER_AREA)
    seg.setInput(np.transpose(cv2.cvtColor(r, cv2.COLOR_BGR2RGB).astype(np.float32) / 255,
                              (2, 0, 1))[None])
    fg = cv2.resize(np.asarray(seg.forward("mask"))[0, 0], (w, h)) > 0.5
    masks = {"female": np.zeros((h, w), bool), "male": np.zeros((h, w), bool)}
    for c in res.characters:
        if c.gender not in masks or c.source == "image":
            continue
        region = np.zeros((h, w), bool)
        region[c.box.y:c.box.y + c.box.h, c.box.x:c.box.x + c.box.w] = True
        masks[c.gender] |= (region & fg)
    return masks


def _load_instsam(sam_root: str):
    """Import the sibling anime-instance-sam package, or return None."""
    import sys
    root = Path(sam_root)
    if not (root / "instsam").is_dir():
        return None
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        from instsam.pipeline import InstanceSeparator  # noqa
        from instsam.sam import SamSegmenter  # noqa
        from instsam.animeseg import AnimeForeground  # noqa
        return {"InstanceSeparator": InstanceSeparator,
                "SamSegmenter": SamSegmenter, "AnimeForeground": AnimeForeground}
    except Exception:
        return None


def per_gender_masks_sam(img, res: DetectResult, pipe, args, mods):
    """Per-gender masks via SAM2 instance separation (no cross-body bleed).

    Reuses the gender pipeline's own person/face boxes as SAM2 prompts, so each
    character gets a clean instance mask; masks are then unioned by gender. This
    is the same SAM2 separation as ../anime-instance-sam, driven by the genders
    already decided here.
    """
    h, w = img.shape[:2]
    # Re-detect with the gender pipeline's detectors so instance boxes line up
    # 1:1 with res.characters (same models, same conf).
    persons = pipe.person.detect(img, conf=args.conf)
    faces = pipe.face.detect(img, conf=args.face_conf)

    fg = mods["AnimeForeground"](args.seg_model) if Path(args.seg_model).is_file() else None
    sam = mods["SamSegmenter"](args.sam_encoder, args.sam_decoder)
    sep = mods["InstanceSeparator"](pipe.person, sam, face=pipe.face, foreground=fg)
    inst = sep.run(img, conf=args.conf, face_conf=args.face_conf,
                   persons=persons, faces=faces)

    # Map each instance (by person box) to a gender from res.characters.
    def key(b):
        return (b.x, b.y, b.w, b.h)
    gender_of = {key(c.box): c.gender for c in res.characters if c.source != "image"}

    masks = {"female": np.zeros((h, w), bool), "male": np.zeros((h, w), bool)}
    for i, ins in enumerate(inst.instances, 1):
        g = gender_of.get(key(ins.box))
        if g not in masks:
            continue
        masks[g] |= (inst.labels == i)
    return masks


def process_one(pipe, img_path: Path, args, out_dir: Path) -> bool:
    img = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
    if img is None:
        print(f"[skip] cannot read {img_path}", file=sys.stderr)
        return False
    res = pipe.run(img, conf=args.conf, face_conf=args.face_conf)
    counts = res.counts()
    print(f"{img_path.name}: {counts['female']} female, {counts['male']} male"
          + (f", {counts['unknown']} unknown" if counts['unknown'] else ""))
    for line in res.explain():
        print(line)
    if args.no_save:
        return True

    stem = img_path.stem
    cv2.imwrite(str(out_dir / f"{stem}_gender.png"), render(img, res))
    with open(out_dir / f"{stem}_gender.json", "w", encoding="utf-8") as fh:
        json.dump(result_json(res), fh, indent=2, ensure_ascii=False)
    if args.masks:
        masks = None
        mods = None if args.no_sam_masks else _load_instsam(args.instance_sam_root)
        have_sam = mods and Path(args.sam_encoder).is_file() and Path(args.sam_decoder).is_file()
        if have_sam:
            try:
                masks = per_gender_masks_sam(img, res, pipe, args, mods)
                method = "SAM2 instance"
            except Exception as e:  # fall back rather than fail the run
                print(f"  [masks] SAM2 path failed ({e}); using box∩fg fallback",
                      file=sys.stderr)
        if masks is None:
            if not Path(args.seg_model).is_file():
                print(f"  [masks skipped] anime-seg model not found: {args.seg_model}\n"
                      "  (download it in ../anime-seg-detect or pass --seg-model)",
                      file=sys.stderr)
            else:
                masks = per_gender_masks(img, res, args.seg_model)
                method = "box∩fg"
        if masks is not None:
            for g, m in masks.items():
                if m.any():
                    cv2.imwrite(str(out_dir / f"{stem}_{g}_mask.png"),
                                m.astype(np.uint8) * 255)
            print(f"  [masks: {method}]")
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Anime character gender detection (CPU, cv2.dnn).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    ap.add_argument("input", help="Image file, or a folder with --batch.")
    ap.add_argument("--batch", action="store_true", help="Treat input as a folder.")
    ap.add_argument("--conf", type=float, default=0.3, help="Person detection conf.")
    ap.add_argument("--face-conf", type=float, default=0.25, help="Face detection conf.")
    ap.add_argument("--masks", action="store_true",
                    help="Also write per-gender masks. Uses SAM2 instance "
                         "separation if ../anime-instance-sam is present (no "
                         "cross-body bleed), else box∩foreground.")
    ap.add_argument("--no-sam-masks", action="store_true",
                    help="Force the plain box∩foreground mask method.")
    ap.add_argument("--out-dir", default="outputs")
    ap.add_argument("--no-save", action="store_true", help="Print only.")
    ap.add_argument("--person-model", default=config.DEFAULT_PERSON_MODEL)
    ap.add_argument("--face-model", default=config.DEFAULT_FACE_MODEL)
    ap.add_argument("--tagger-model", default=config.DEFAULT_TAGGER_MODEL)
    ap.add_argument("--tags", default=config.DEFAULT_TAGS_CSV)
    ap.add_argument("--seg-model", default=config.DEFAULT_SEG_MODEL)
    ap.add_argument("--instance-sam-root", default=config.INSTANCE_SAM_ROOT,
                    help="Path to the anime-instance-sam sibling project.")
    ap.add_argument("--sam-encoder", default=config.DEFAULT_SAM_ENCODER)
    ap.add_argument("--sam-decoder", default=config.DEFAULT_SAM_DECODER)
    args = ap.parse_args(argv)

    pipe = GenderPipeline(
        person=YoloDetector(args.person_model),
        face=YoloDetector(args.face_model),
        classifier=GenderClassifier(args.tagger_model, args.tags),
    )
    out_dir = Path(args.out_dir)
    if not args.no_save:
        out_dir.mkdir(parents=True, exist_ok=True)

    in_path = Path(args.input)
    if args.batch:
        if not in_path.is_dir():
            print(f"Error: --batch needs a folder, got {in_path}", file=sys.stderr)
            return 1
        files = sorted(p for p in in_path.iterdir()
                       if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
        if not files:
            print(f"No images in {in_path}", file=sys.stderr)
            return 1
        for f in files:
            process_one(pipe, f, args, out_dir)
        return 0

    if not in_path.is_file():
        print(f"Error: file not found: {in_path}", file=sys.stderr)
        return 1
    process_one(pipe, in_path, args, out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
