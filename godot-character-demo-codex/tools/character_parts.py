from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps


REQUIRED_FIELDS = {"id", "bone", "pivot", "z_index", "polygons", "extensions"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export cropped 2D character rig parts.")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--cutout", type=Path, default=Path("assets/character_cutout.png"))
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("assets/parts"))
    parser.add_argument("--manifest", type=Path, default=Path("assets/parts_manifest.json"))
    parser.add_argument("--captures", type=Path, default=Path("captures"))
    parser.add_argument("--orientation", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def load_spec(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def validate_spec(spec: dict) -> list[str]:
    errors: list[str] = []
    parts = spec.get("parts", [])
    required = spec.get("required_parts", [])
    by_id: dict[str, dict] = {}

    for index, part in enumerate(parts):
        missing = REQUIRED_FIELDS.difference(part)
        if missing:
            errors.append(f"part {index} missing {sorted(missing)}")
            continue
        part_id = str(part["id"])
        if part_id in by_id:
            errors.append(f"duplicate part id {part_id}")
        by_id[part_id] = part
        if not part.get("generated"):
            polygons = part.get("polygons", [])
            if not polygons or any(len(polygon) < 3 for polygon in polygons):
                errors.append(f"{part_id} needs polygons with at least three points")
        if len(part.get("pivot", [])) != 2:
            errors.append(f"{part_id} pivot must contain two numbers")

    for part_id in required:
        if part_id not in by_id:
            errors.append(f"missing required part {part_id}")
    if len(parts) != len(required):
        errors.append(f"expected {len(required)} parts, found {len(parts)}")
    return errors


def normalize_spec_for_orientation(spec: dict, facing: str) -> dict:
    if facing == "screen_left":
        return spec
    if facing != "screen_right":
        raise ValueError(f"cannot normalize unresolved source facing: {facing}")
    width = float(spec["source_size"][0])
    for part in spec.get("parts", []):
        if len(part.get("pivot", [])) == 2:
            part["pivot"][0] = width - float(part["pivot"][0])
        for polygon in part.get("polygons", []):
            for point in polygon:
                point[0] = width - float(point[0])
        for extension in part.get("extensions", []):
            center = extension.get("center", [])
            if len(center) == 2:
                center[0] = width - float(center[0])
        if len(part.get("local_position", [])) == 2:
            part["local_position"][0] = -float(part["local_position"][0])
    return spec


def load_orientation(path: Path | None, source_path: Path) -> dict:
    if path is None:
        raise ValueError(
            "--orientation is required; run detect_source_orientation.js first"
        )
    with path.open("r", encoding="utf-8") as handle:
        orientation = json.load(handle)
    source_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()
    if orientation.get("source_sha256") != source_hash:
        raise ValueError("orientation source hash does not match the input image")
    confidence = float(orientation.get("confidence", 0.0))
    minimum = float(orientation.get("minimum_confidence", 0.7))
    facing = str(orientation.get("facing", "unknown"))
    if facing not in {"screen_left", "screen_right"} or confidence < minimum:
        raise ValueError("source facing is unresolved or below confidence threshold")
    return orientation


def polygon_mask(size: tuple[int, int], polygons: list[list[list[int]]]) -> np.ndarray:
    mask_image = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask_image)
    for polygon in polygons:
        draw.polygon([tuple(point) for point in polygon], fill=255)
    return np.asarray(mask_image) > 0


def extension_mask(size: tuple[int, int], extensions: list[dict]) -> np.ndarray:
    mask_image = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask_image)
    for extension in extensions:
        x, y = extension["center"]
        radius = int(extension["radius"])
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=255)
    return np.asarray(mask_image) > 0


def propagate_edge_colors(
    source_rgb: np.ndarray, base_mask: np.ndarray, target_mask: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    colors = np.zeros_like(source_rgb)
    colors[base_mask] = source_rgb[base_mask]
    known = base_mask.copy()
    target = target_mask.copy()

    for _ in range(96):
        missing = target & ~known
        if not missing.any():
            break
        additions = np.zeros_like(known)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            shifted_known = np.roll(known, (dy, dx), axis=(0, 1))
            candidates = missing & shifted_known & ~additions
            if candidates.any():
                shifted_colors = np.roll(colors, (dy, dx), axis=(0, 1))
                colors[candidates] = shifted_colors[candidates]
                additions |= candidates
        if not additions.any():
            break
        known |= additions
    return colors, known & target


def crop_rgba(rgba: np.ndarray, margin: int = 4) -> tuple[np.ndarray, tuple[int, int]]:
    alpha_points = np.argwhere(rgba[:, :, 3] > 0)
    if alpha_points.size == 0:
        raise ValueError("part has no visible pixels")
    top, left = alpha_points.min(axis=0)
    bottom, right = alpha_points.max(axis=0)
    top = max(0, int(top) - margin)
    left = max(0, int(left) - margin)
    bottom = min(rgba.shape[0] - 1, int(bottom) + margin)
    right = min(rgba.shape[1] - 1, int(right) + margin)
    return rgba[top : bottom + 1, left : right + 1], (left, top)


def make_sword() -> np.ndarray:
    image = Image.new("RGBA", (250, 32), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((9, 10, 222, 22), radius=5, fill=(210, 226, 241, 255))
    draw.polygon([(222, 10), (246, 16), (222, 22)], fill=(235, 244, 252, 255))
    draw.rectangle((7, 3, 13, 29), fill=(214, 168, 75, 255))
    draw.rounded_rectangle((0, 12, 10, 20), radius=3, fill=(67, 80, 105, 255))
    return np.asarray(image)


def export_parts(args: argparse.Namespace, spec: dict) -> list[dict]:
    source_image = Image.open(args.source).convert("RGB")
    cutout_image = Image.open(args.cutout).convert("RGBA")
    if source_image.size != cutout_image.size:
        raise ValueError("source and cutout sizes differ")

    orientation = load_orientation(args.orientation, args.source)
    original_facing = str(orientation["facing"])
    if original_facing == "screen_right":
        source_image = ImageOps.mirror(source_image)
        cutout_image = ImageOps.mirror(cutout_image)
        spec = normalize_spec_for_orientation(spec, original_facing)

    source_rgb = np.asarray(source_image)
    cutout_rgba = np.asarray(cutout_image)
    source_alpha = cutout_rgba[:, :, 3]
    width, height = source_image.size
    args.output.mkdir(parents=True, exist_ok=True)
    args.captures.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []

    for part in spec["parts"]:
        if part.get("generated") == "sword":
            cropped = make_sword()
            offset = (0, 0)
        else:
            shape = polygon_mask((width, height), part["polygons"])
            base_mask = shape & (source_alpha > 16)
            expanded = base_mask | extension_mask((width, height), part["extensions"])
            colors, filled = propagate_edge_colors(source_rgb, base_mask, expanded)
            rgba = np.zeros((height, width, 4), dtype=np.uint8)
            rgba[:, :, :3] = colors
            rgba[:, :, 3] = np.where(base_mask, source_alpha, np.where(filled, 255, 0))
            cropped, offset = crop_rgba(rgba)

        output_path = args.output / f"{part['id']}.png"
        Image.fromarray(cropped, "RGBA").save(output_path)
        entry = {
            "id": part["id"],
            "texture": f"res://assets/parts/{part['id']}.png",
            "bone": part["bone"],
            "pivot": part["pivot"],
            "offset": list(offset),
            "z_index": part["z_index"],
            "size": [int(cropped.shape[1]), int(cropped.shape[0])],
        }
        if "local_position" in part:
            entry["local_position"] = part["local_position"]
        manifest.append(entry)

    with args.manifest.open("w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=True, indent=2)
        handle.write("\n")
    orientation["runtime_facing"] = "screen_left"
    orientation["normalization_applied"] = original_facing == "screen_right"
    with args.orientation.open("w", encoding="utf-8") as handle:
        json.dump(orientation, handle, ensure_ascii=True, indent=2)
        handle.write("\n")
    write_diagnostics(source_image.size, manifest, args)
    return manifest


def write_diagnostics(size: tuple[int, int], manifest: list[dict], args: argparse.Namespace) -> None:
    composite = Image.new("RGBA", size, (0, 0, 0, 0))
    labels = Image.new("RGBA", size, (15, 22, 36, 255))
    label_draw = ImageDraw.Draw(labels)
    colors = [
        (255, 90, 90, 120), (90, 220, 255, 120), (255, 205, 70, 120),
        (145, 110, 255, 120), (90, 235, 150, 120),
    ]
    for index, entry in enumerate(sorted(manifest, key=lambda item: item["z_index"])):
        if entry["id"] == "sword":
            continue
        part = Image.open(args.output / f"{entry['id']}.png").convert("RGBA")
        position = tuple(entry["offset"])
        composite.alpha_composite(part, position)
        tint = Image.new("RGBA", part.size, colors[index % len(colors)])
        tint.putalpha(part.getchannel("A").point(lambda value: min(120, value)))
        labels.alpha_composite(tint, position)
        px, py = entry["pivot"]
        label_draw.ellipse((px - 4, py - 4, px + 4, py + 4), fill=(255, 255, 255, 255))
        label_draw.text((px + 6, py - 7), entry["id"], fill=(255, 255, 255, 255))
    composite.save(args.captures / "parts_rest_composite.png")
    labels.save(args.captures / "parts_debug_labels.png")


def main() -> int:
    args = parse_args()
    spec = load_spec(args.spec)
    errors = validate_spec(spec)
    if errors:
        for error in errors:
            print("FAIL", error)
        return 1
    print(f"PASS {len(spec['parts'])} part specifications")
    if args.dry_run:
        return 0
    manifest = export_parts(args, spec)
    print(f"PASS exported {len(manifest)} parts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
