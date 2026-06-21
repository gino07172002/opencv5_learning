from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "assets" / "poolside_redo"
PART_DIR = OUT_DIR / "parts"
QA_DIR = OUT_DIR / "qa"
MANIFEST = OUT_DIR / "stage1_manifest.json"
CANVAS = (1024, 1536)


PART_ORDER = [
    "partner_body",
    "dancer_left_leg",
    "dancer_right_leg",
    "dancer_hips",
    "dancer_torso",
    "dancer_left_arm",
    "dancer_right_arm",
    "dancer_head",
    "dancer_hair",
]


PIVOTS = {
    "partner_body": (690, 780),
    "dancer_left_leg": (448, 930),
    "dancer_right_leg": (532, 930),
    "dancer_hips": (492, 900),
    "dancer_torso": (492, 720),
    "dancer_left_arm": (410, 610),
    "dancer_right_arm": (565, 610),
    "dancer_head": (492, 470),
    "dancer_hair": (492, 455),
}


def ensure_dirs() -> None:
    for path in (OUT_DIR, PART_DIR, QA_DIR):
        path.mkdir(parents=True, exist_ok=True)


def rgba_canvas() -> Image.Image:
    return Image.new("RGBA", CANVAS, (0, 0, 0, 0))


def bbox_or_error(image: Image.Image, name: str) -> tuple[int, int, int, int]:
    bbox = image.getchannel("A").getbbox()
    if bbox is None:
        raise RuntimeError(f"{name} produced an empty alpha mask")
    return bbox


def crop_part(image: Image.Image, name: str) -> dict:
    bbox = bbox_or_error(image, name)
    cropped = image.crop(bbox)
    path = PART_DIR / f"{name}.png"
    cropped.save(path)
    alpha = cropped.getchannel("A")
    pivot = PIVOTS[name]
    record = {
        "path": str(path.relative_to(ROOT)).replace("\\", "/"),
        "bbox": list(bbox),
        "size": [cropped.width, cropped.height],
        "center": [round((bbox[0] + bbox[2]) * 0.5, 2), round((bbox[1] + bbox[3]) * 0.5, 2)],
        "pivot": list(pivot),
        "offset_from_pivot": [
            round((bbox[0] + bbox[2]) * 0.5 - pivot[0], 2),
            round((bbox[1] + bbox[3]) * 0.5 - pivot[1], 2),
        ],
        "alpha_px": int(sum(1 for value in alpha.getdata() if value > 8)),
    }
    return record


def draw_background() -> str:
    image = Image.new("RGB", CANVAS, (132, 210, 226))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1024, 500), fill=(126, 207, 229))
    draw.rectangle((0, 500, 1024, 1536), fill=(239, 226, 195))
    for y in range(535, 1536, 90):
        draw.line((0, y, 1024, y - 45), fill=(219, 205, 177), width=4)
    for x in range(-200, 1100, 145):
        draw.line((x, 500, x + 500, 1536), fill=(225, 211, 181), width=3)
    draw.rounded_rectangle((70, 180, 955, 565), radius=38, fill=(45, 155, 203), outline=(242, 250, 252), width=16)
    for y in range(220, 540, 46):
        draw.arc((75, y - 24, 950, y + 92), 0, 180, fill=(128, 220, 242), width=3)
    draw.rectangle((0, 560, 1024, 610), fill=(245, 239, 220))
    draw.ellipse((742, 730, 890, 870), fill=(250, 170, 96), outline=(255, 242, 218), width=10)
    draw.ellipse((785, 773, 846, 831), fill=(80, 184, 214))
    path = OUT_DIR / "clean_background.png"
    image.save(path)
    source_path = OUT_DIR / "source.png"
    image.save(source_path)
    return str(path.relative_to(ROOT)).replace("\\", "/")


def rounded_poly(draw: ImageDraw.ImageDraw, points: list[tuple[int, int]], fill: tuple[int, int, int, int]) -> None:
    draw.polygon(points, fill=fill)
    for x, y in points:
        draw.ellipse((x - 11, y - 11, x + 11, y + 11), fill=fill)


def limb(points: list[tuple[int, int]], radius: int, fill: tuple[int, int, int, int]) -> Image.Image:
    image = rgba_canvas()
    draw = ImageDraw.Draw(image)
    draw.line(points, fill=fill, width=radius * 2, joint="curve")
    for x, y in points:
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill)
    return image.filter(ImageFilter.GaussianBlur(0.35))


def draw_parts() -> dict:
    skin = (226, 154, 116, 255)
    skin_shadow = (205, 126, 98, 255)
    suit = (33, 109, 164, 255)
    suit_hi = (63, 151, 202, 255)
    hair = (92, 62, 48, 255)
    hair_hi = (132, 88, 60, 230)
    partner = (77, 102, 132, 190)

    full_parts: dict[str, Image.Image] = {}

    p = rgba_canvas()
    d = ImageDraw.Draw(p)
    d.ellipse((575, 260, 805, 492), fill=(88, 113, 143, 150))
    d.rounded_rectangle((606, 452, 775, 1035), radius=70, fill=partner)
    d.line((625, 600, 540, 810), fill=(77, 102, 132, 145), width=58)
    d.line((755, 598, 833, 810), fill=(77, 102, 132, 145), width=58)
    d.line((652, 990, 610, 1370), fill=(77, 102, 132, 155), width=64)
    d.line((730, 990, 775, 1370), fill=(77, 102, 132, 155), width=64)
    full_parts["partner_body"] = p.filter(ImageFilter.GaussianBlur(0.6))

    full_parts["dancer_left_leg"] = limb([(448, 920), (405, 1110), (365, 1390)], 34, skin)
    full_parts["dancer_right_leg"] = limb([(532, 920), (575, 1110), (620, 1390)], 34, skin)

    p = rgba_canvas()
    d = ImageDraw.Draw(p)
    d.rounded_rectangle((394, 828, 590, 1010), radius=78, fill=suit)
    d.polygon([(402, 900), (488, 1035), (582, 900)], fill=suit_hi)
    full_parts["dancer_hips"] = p.filter(ImageFilter.GaussianBlur(0.35))

    p = rgba_canvas()
    d = ImageDraw.Draw(p)
    rounded_poly(d, [(420, 575), (565, 575), (618, 845), (490, 910), (365, 845)], suit)
    d.polygon([(443, 590), (545, 590), (575, 820), (492, 875), (410, 820)], fill=suit_hi)
    d.line((418, 612, 375, 790), fill=skin_shadow, width=20)
    d.line((566, 612, 612, 790), fill=skin_shadow, width=20)
    full_parts["dancer_torso"] = p.filter(ImageFilter.GaussianBlur(0.3))

    full_parts["dancer_left_arm"] = limb([(410, 600), (325, 755), (290, 910)], 26, skin)
    full_parts["dancer_right_arm"] = limb([(565, 600), (650, 755), (693, 910)], 26, skin)

    p = rgba_canvas()
    d = ImageDraw.Draw(p)
    d.ellipse((384, 315, 600, 540), fill=skin)
    d.ellipse((430, 410, 450, 430), fill=(84, 55, 76, 255))
    d.ellipse((535, 410, 555, 430), fill=(84, 55, 76, 255))
    d.arc((450, 438, 535, 490), 15, 165, fill=(125, 64, 76, 255), width=5)
    d.rectangle((454, 522, 530, 595), fill=skin)
    full_parts["dancer_head"] = p.filter(ImageFilter.GaussianBlur(0.2))

    p = rgba_canvas()
    d = ImageDraw.Draw(p)
    d.ellipse((348, 260, 637, 560), fill=hair)
    d.pieslice((355, 262, 635, 610), 0, 180, fill=hair)
    d.polygon([(370, 395), (320, 710), (430, 548)], fill=hair)
    d.polygon([(590, 390), (675, 695), (555, 550)], fill=hair)
    d.arc((390, 290, 585, 510), 205, 335, fill=hair_hi, width=12)
    full_parts["dancer_hair"] = p.filter(ImageFilter.GaussianBlur(0.35))

    parts = {}
    masks_dir = OUT_DIR / "masks"
    masks_dir.mkdir(exist_ok=True)
    for name in PART_ORDER:
        parts[name] = crop_part(full_parts[name], name)
        alpha_path = masks_dir / f"{name}.png"
        full_parts[name].getchannel("A").save(alpha_path)
        parts[name]["mask"] = str(alpha_path.relative_to(ROOT)).replace("\\", "/")
    return parts


def checkerboard(size: tuple[int, int], cell: int = 16) -> Image.Image:
    image = Image.new("RGB", size, (218, 218, 218))
    draw = ImageDraw.Draw(image)
    for y in range(0, size[1], cell):
        for x in range(0, size[0], cell):
            if ((x // cell) + (y // cell)) % 2:
                draw.rectangle((x, y, x + cell - 1, y + cell - 1), fill=(245, 245, 245))
    return image


def part_preview(record: dict, label: str, size: tuple[int, int] = (220, 330)) -> Image.Image:
    rgba = Image.open(ROOT / record["path"]).convert("RGBA")
    bg = checkerboard(size)
    rgba.thumbnail((size[0] - 16, size[1] - 44), Image.Resampling.LANCZOS)
    bg.paste(rgba, ((size[0] - rgba.width) // 2, 30 + (size[1] - 44 - rgba.height) // 2), rgba)
    draw = ImageDraw.Draw(bg)
    draw.text((8, 8), label, fill=(0, 0, 0))
    return bg


def save_contact_sheet(manifest: dict) -> str:
    tiles = []
    bg = Image.open(ROOT / manifest["clean_background"]).convert("RGB")
    bg.thumbnail((220, 330), Image.Resampling.LANCZOS)
    tile = Image.new("RGB", (220, 330), (235, 235, 235))
    tile.paste(bg, ((220 - bg.width) // 2, 30))
    ImageDraw.Draw(tile).text((8, 8), "clean background", fill=(0, 0, 0))
    tiles.append(tile)
    for name in PART_ORDER:
        tiles.append(part_preview(manifest["parts"][name], name))

    cols = 5
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 220, rows * 330), (255, 255, 255))
    for index, tile in enumerate(tiles):
        sheet.paste(tile, ((index % cols) * 220, (index // cols) * 330))
    path = QA_DIR / "stage1_contact_sheet.png"
    sheet.save(path)
    return str(path.relative_to(ROOT)).replace("\\", "/")


def build() -> dict:
    ensure_dirs()
    background = draw_background()
    parts = draw_parts()
    manifest = {
        "stage": 1,
        "asset_mode": "safe_generated_poolside_rhythm",
        "source": "assets/poolside_redo/source.png",
        "clean_background": background,
        "canvas": list(CANVAS),
        "part_order": PART_ORDER,
        "parts": parts,
        "notes": [
            "Generated safe, non-explicit poolside rhythm assets.",
            "Cropped PNG parts include pivots and offsets for Spine/Godot rigging.",
        ],
    }
    manifest["qa_contact_sheet"] = save_contact_sheet(manifest)
    MANIFEST.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    manifest = build()
    print(f"wrote {MANIFEST.relative_to(ROOT)}")
    print(f"wrote {manifest['qa_contact_sheet']}")


if __name__ == "__main__":
    main()
