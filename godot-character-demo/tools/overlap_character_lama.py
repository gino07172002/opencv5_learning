from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from tools.lama_flat_inpaint import run_lama_session


def _load_cv2():
    root = Path(r"D:\opencv5\opencv\build\python")
    if root.is_dir() and str(root) not in sys.path:
        sys.path.insert(0, str(root))
    import cv2

    return cv2


cv2 = _load_cv2()

DEFAULT_CONFIG = Path(__file__).with_name("overlap_character_case.json")
DEFAULT_MODEL = Path(__file__).resolve().parents[1] / "models" / "lama_fp32.onnx"


def box_mask(
    shape: tuple[int, int],
    box: tuple[int, int, int, int],
) -> np.ndarray:
    height, width = shape
    x, y, box_width, box_height = box
    left = max(0, int(x))
    top = max(0, int(y))
    right = min(width, int(x + box_width))
    bottom = min(height, int(y + box_height))
    mask = np.zeros((height, width), dtype=bool)
    if right > left and bottom > top:
        mask[top:bottom, left:right] = True
    return mask


def resolve_mask_conflicts(
    rear: np.ndarray,
    front: np.ndarray,
    foreground: np.ndarray,
    rear_center: tuple[float, float],
    front_center: tuple[float, float],
) -> tuple[np.ndarray, np.ndarray]:
    rear_out = rear.astype(bool) & foreground.astype(bool)
    front_out = front.astype(bool) & foreground.astype(bool)
    conflict = rear_out & front_out
    rear_out[conflict] = False
    return rear_out, front_out


def largest_connected_component(mask: np.ndarray) -> np.ndarray:
    binary = mask.astype(np.uint8)
    component_count, labels, stats, _ = cv2.connectedComponentsWithStats(
        binary,
        connectivity=8,
    )
    if component_count <= 1:
        return mask.astype(bool)
    largest_label = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return labels == largest_label


def estimate_hidden_region(
    rear_visible: np.ndarray,
    front_visible: np.ndarray,
    direction: tuple[float, float],
    extension_pixels: int = 24,
    contact_radius: int = 12,
) -> np.ndarray:
    rear = rear_visible.astype(np.uint8)
    front = front_visible.astype(bool)
    dx, dy = direction
    norm = float(np.hypot(dx, dy))
    if norm <= 1e-6:
        raise ValueError("extension direction must be non-zero")
    dx /= norm
    dy /= norm

    extended = rear.copy()
    for step in range(1, extension_pixels + 1):
        matrix = np.float32([[1, 0, dx * step], [0, 1, dy * step]])
        shifted = cv2.warpAffine(
            rear,
            matrix,
            (rear.shape[1], rear.shape[0]),
            flags=cv2.INTER_NEAREST,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
        extended |= shifted

    kernel_size = max(1, contact_radius * 2 + 1)
    kernel = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE,
        (kernel_size, kernel_size),
    )
    contact = cv2.dilate(rear, kernel) > 0
    hole = (extended > 0) & ~rear_visible.astype(bool) & front & contact

    max_area = max(1, int(rear_visible.sum() * 0.049))
    if int(hole.sum()) > max_area:
        distance = cv2.distanceTransform(
            (~rear_visible.astype(bool)).astype(np.uint8),
            cv2.DIST_L2,
            3,
        )
        coordinates = np.argwhere(hole)
        values = distance[hole]
        keep_indices = np.argsort(values, kind="stable")[:max_area]
        limited = np.zeros_like(hole)
        kept = coordinates[keep_indices]
        limited[kept[:, 0], kept[:, 1]] = True
        hole = limited
    return hole


def build_inpaint_context_mask(
    hole: np.ndarray,
    front_visible: np.ndarray,
) -> np.ndarray:
    front = front_visible.astype(bool)
    if (hole.astype(bool) & ~front).any():
        raise ValueError("hidden region must be inside the front layer")
    return front.copy()


def palette_constrained_fill(
    original_rgb: np.ndarray,
    generated_rgb: np.ndarray,
    rear_visible: np.ndarray,
    hole: np.ndarray,
    max_lab_distance: float = 12.0,
) -> tuple[np.ndarray, int]:
    visible = rear_visible.astype(bool)
    target = hole.astype(bool)
    if not visible.any():
        raise ValueError("rear visible mask is empty")

    sampling_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    sampling_visible = cv2.erode(
        visible.astype(np.uint8),
        sampling_kernel,
    ) > 0
    if not sampling_visible.any():
        sampling_visible = visible

    distance_input = (~sampling_visible).astype(np.uint8)
    _, nearest_labels = cv2.distanceTransformWithLabels(
        distance_input,
        cv2.DIST_L2,
        5,
        labelType=cv2.DIST_LABEL_PIXEL,
    )
    palette = np.zeros((int(nearest_labels.max()) + 1, 3), dtype=np.uint8)
    palette[nearest_labels[sampling_visible]] = original_rgb[sampling_visible]
    nearest_image = palette[nearest_labels]
    nearest_image = cv2.GaussianBlur(nearest_image, (0, 0), sigmaX=3.0)
    nearest_colors = nearest_image[target]
    generated_colors = generated_rgb[target]

    generated_lab = cv2.cvtColor(
        generated_colors.reshape(-1, 1, 3),
        cv2.COLOR_RGB2LAB,
    ).reshape(-1, 3).astype(np.float32)
    nearest_lab = cv2.cvtColor(
        nearest_colors.reshape(-1, 1, 3),
        cv2.COLOR_RGB2LAB,
    ).reshape(-1, 3).astype(np.float32)
    replace = np.linalg.norm(generated_lab - nearest_lab, axis=1) > max_lab_distance

    result = original_rgb.copy()
    result[target] = generated_colors
    target_colors = result[target]
    target_colors[replace] = nearest_colors[replace]
    result[target] = target_colors
    return result, int(replace.sum())


def _box_center(box: tuple[int, int, int, int]) -> tuple[float, float]:
    x, y, width, height = box
    return x + width * 0.5, y + height * 0.5


def _local_box(
    box: dict,
    crop: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    left, top, _, _ = crop
    return (
        int(box["x"]) - left,
        int(box["y"]) - top,
        int(box["w"]),
        int(box["h"]),
    )


def _shrink_box(
    box: tuple[int, int, int, int],
    fraction: float,
) -> tuple[int, int, int, int]:
    x, y, width, height = box
    inset_x = int(width * fraction)
    inset_y = int(height * fraction)
    return (
        x + inset_x,
        y + inset_y,
        max(1, width - inset_x * 2),
        max(1, height - inset_y * 2),
    )


def expand_box(
    box: tuple[int, int, int, int],
    fraction: float,
    sides: tuple[bool, bool, bool, bool] = (True, True, True, True),
) -> tuple[int, int, int, int]:
    x, y, width, height = box
    grow_x = int(round(width * fraction))
    grow_y = int(round(height * fraction))
    grow_left = grow_x if sides[0] else 0
    grow_top = grow_y if sides[1] else 0
    grow_right = grow_x if sides[2] else 0
    grow_bottom = grow_y if sides[3] else 0
    return (
        x - grow_left,
        y - grow_top,
        width + grow_left + grow_right,
        height + grow_top + grow_bottom,
    )


def grabcut_person_mask(
    bgr: np.ndarray,
    foreground: np.ndarray,
    target_box: tuple[int, int, int, int],
    other_box: tuple[int, int, int, int],
    region_expand_fraction: float = 0.0,
    region_expand_sides: tuple[bool, bool, bool, bool] = (
        True,
        True,
        True,
        True,
    ),
) -> np.ndarray:
    shape = foreground.shape
    target_region = box_mask(
        shape,
        expand_box(
            target_box,
            region_expand_fraction,
            region_expand_sides,
        ),
    )
    other_region = box_mask(shape, other_box)
    target_core = box_mask(shape, _shrink_box(target_box, 0.18))
    other_core = box_mask(shape, _shrink_box(other_box, 0.20))

    labels = np.full(shape, cv2.GC_BGD, dtype=np.uint8)
    labels[foreground & target_region] = cv2.GC_PR_FGD
    labels[foreground & target_core & ~other_core] = cv2.GC_FGD
    labels[foreground & other_core & ~target_region] = cv2.GC_BGD
    labels[~foreground] = cv2.GC_BGD

    if not (labels == cv2.GC_FGD).any():
        labels[foreground & target_core] = cv2.GC_FGD
    background_model = np.zeros((1, 65), np.float64)
    foreground_model = np.zeros((1, 65), np.float64)
    cv2.grabCut(
        bgr,
        labels,
        None,
        background_model,
        foreground_model,
        4,
        cv2.GC_INIT_WITH_MASK,
    )
    result = np.isin(labels, [cv2.GC_FGD, cv2.GC_PR_FGD])
    result &= foreground & target_region
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    result = cv2.morphologyEx(
        result.astype(np.uint8),
        cv2.MORPH_CLOSE,
        kernel,
    ) > 0
    return largest_connected_component(result & foreground)


def _rgba(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    return np.dstack([rgb, alpha.astype(np.uint8)])


def _save_rgba(path: Path, rgb: np.ndarray, mask: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(_rgba(rgb, mask.astype(np.uint8) * 255)).save(path)


def _save_mask(path: Path, mask: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(mask.astype(np.uint8) * 255).save(path)


def _checkerboard(size: tuple[int, int], tile: int = 40) -> Image.Image:
    width, height = size
    image = Image.new("RGBA", size, "#30343bff")
    draw = ImageDraw.Draw(image)
    for y in range(0, height, tile):
        for x in range(0, width, tile):
            if (x // tile + y // tile) % 2 == 0:
                draw.rectangle((x, y, x + tile - 1, y + tile - 1), fill="#555b66")
    return image


def _render_layer(rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
    checker = _checkerboard((rgb.shape[1], rgb.shape[0]))
    checker.paste(
        Image.fromarray(rgb),
        (0, 0),
        Image.fromarray(mask.astype(np.uint8) * 255),
    )
    return np.asarray(checker)


def _comparison_sheet(
    panels: list[tuple[str, np.ndarray]],
    output_path: Path,
) -> None:
    width = max(panel.shape[1] for _, panel in panels)
    height = max(panel.shape[0] for _, panel in panels)
    columns = 3
    rows = (len(panels) + columns - 1) // columns
    header = 32
    sheet = Image.new("RGB", (width * columns, (height + header) * rows), "#131b2a")
    draw = ImageDraw.Draw(sheet)
    for index, (label, panel) in enumerate(panels):
        column = index % columns
        row = index // columns
        x = column * width
        y = row * (height + header)
        draw.text((x + 10, y + 9), label, fill="#eef2f8")
        sheet.paste(Image.fromarray(panel), (x, y + header))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path)


def _mask_overlay(rgb: np.ndarray, mask: np.ndarray, color: tuple[int, int, int]) -> np.ndarray:
    result = rgb.astype(np.float32).copy()
    result[mask] = result[mask] * 0.35 + np.asarray(color, np.float32) * 0.65
    return np.clip(result, 0, 255).astype(np.uint8)


def _create_session(model_path: Path):
    import onnxruntime as ort

    return ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Separate two overlapping anime characters and fill the rear layer."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    project_dir = Path(__file__).resolve().parents[1]
    config = json.loads(args.config.read_text(encoding="utf-8"))
    source_path = (project_dir / config["source"]).resolve()
    foreground_path = (project_dir / config["foreground_mask"]).resolve()
    detector_path = (project_dir / config["detector_json"]).resolve()
    output_dir = project_dir / config["output"]
    output_dir.mkdir(parents=True, exist_ok=True)

    source_rgb_full = np.asarray(Image.open(source_path).convert("RGB"))
    source_bgr_full = cv2.cvtColor(source_rgb_full, cv2.COLOR_RGB2BGR)
    foreground_full = np.asarray(Image.open(foreground_path).convert("L")) > 127
    detector = json.loads(detector_path.read_text(encoding="utf-8"))
    crop = tuple(int(value) for value in config["crop"])
    left, top, right, bottom = crop
    rgb = source_rgb_full[top:bottom, left:right].copy()
    bgr = source_bgr_full[top:bottom, left:right].copy()
    foreground = foreground_full[top:bottom, left:right].copy()

    rear_data = detector["characters"][int(config["rear_character_index"])]
    front_data = detector["characters"][int(config["front_character_index"])]
    rear_box = _local_box(rear_data["box"], crop)
    front_box = _local_box(front_data["box"], crop)
    rear_candidate = grabcut_person_mask(
        bgr,
        foreground,
        rear_box,
        front_box,
        region_expand_fraction=0.08,
    )
    front_candidate = grabcut_person_mask(
        bgr,
        foreground,
        front_box,
        rear_box,
        region_expand_fraction=0.40,
        region_expand_sides=(True, False, False, False),
    )
    rear_visible, front_visible = resolve_mask_conflicts(
        rear_candidate,
        front_candidate,
        foreground,
        _box_center(rear_box),
        _box_center(front_box),
    )

    rear_center = np.asarray(_box_center(rear_box))
    front_center = np.asarray(_box_center(front_box))
    direction_v = front_center - rear_center
    direction = (float(direction_v[0]), float(direction_v[1]))
    hole = estimate_hidden_region(
        rear_visible,
        front_visible,
        direction,
        extension_pixels=38,
        contact_radius=20,
    )
    if not rear_visible.any() or not front_visible.any():
        raise SystemExit("Character separation produced an empty layer")
    if not hole.any():
        raise SystemExit("Hidden-region estimation produced an empty hole")

    session = _create_session(args.model.resolve())
    inpaint_context = build_inpaint_context_mask(hole, front_visible)
    inpainted_context_rgb = run_lama_session(session, rgb, inpaint_context)
    raw_completed_rgb = rgb.copy()
    raw_completed_rgb[hole] = inpainted_context_rgb[hole]
    completed_rgb, palette_replaced_pixels = palette_constrained_fill(
        rgb,
        raw_completed_rgb,
        rear_visible,
        hole,
    )
    rear_completed_alpha = rear_visible | hole

    source_out = output_dir / "source.png"
    union_out = output_dir / "union_foreground.png"
    rear_out = output_dir / "rear_visible.png"
    front_out = output_dir / "front_visible.png"
    rear_mask_out = output_dir / "rear_mask.png"
    front_mask_out = output_dir / "front_mask.png"
    hole_out = output_dir / "overlap_hole.png"
    context_out = output_dir / "inpaint_context.png"
    raw_lama_out = output_dir / "rear_lama_raw.png"
    completed_out = output_dir / "rear_lama_completed.png"
    recomposite_out = output_dir / "recomposite.png"
    comparison_out = output_dir / "comparison.png"

    Image.fromarray(rgb).save(source_out)
    _save_mask(union_out, foreground)
    _save_rgba(rear_out, rgb, rear_visible)
    _save_rgba(front_out, rgb, front_visible)
    _save_mask(rear_mask_out, rear_visible)
    _save_mask(front_mask_out, front_visible)
    _save_mask(hole_out, hole)
    _save_mask(context_out, inpaint_context)
    _save_rgba(raw_lama_out, raw_completed_rgb, rear_completed_alpha)
    _save_rgba(completed_out, completed_rgb, rear_completed_alpha)

    recomposite = _checkerboard((rgb.shape[1], rgb.shape[0]))
    recomposite.alpha_composite(
        Image.fromarray(_rgba(completed_rgb, rear_completed_alpha.astype(np.uint8) * 255), "RGBA")
    )
    recomposite.alpha_composite(
        Image.fromarray(_rgba(rgb, front_visible.astype(np.uint8) * 255), "RGBA")
    )
    recomposite.convert("RGB").save(recomposite_out)

    _comparison_sheet(
        [
            ("SOURCE CROP", rgb),
            ("REAR VISIBLE", _render_layer(rgb, rear_visible)),
            ("FRONT VISIBLE", _render_layer(rgb, front_visible)),
            ("ESTIMATED HOLE", _mask_overlay(rgb, hole, (255, 40, 180))),
            ("RAW LAMA", _render_layer(raw_completed_rgb, rear_completed_alpha)),
            ("PALETTE CONSTRAINED", _render_layer(completed_rgb, rear_completed_alpha)),
            ("RECOMPOSITE", np.asarray(recomposite.convert("RGB"))),
        ],
        comparison_out,
    )
    report = {
        "source": str(source_path),
        "crop": list(crop),
        "rear_box": list(rear_box),
        "front_box": list(front_box),
        "foreground_pixels": int(foreground.sum()),
        "rear_visible_pixels": int(rear_visible.sum()),
        "front_visible_pixels": int(front_visible.sum()),
        "visible_overlap_pixels": int((rear_visible & front_visible).sum()),
        "hole_pixels": int(hole.sum()),
        "inpaint_context_pixels": int(inpaint_context.sum()),
        "palette_replaced_pixels": palette_replaced_pixels,
        "palette_replaced_ratio": float(palette_replaced_pixels / hole.sum()),
        "hole_rear_ratio": float(hole.sum() / rear_visible.sum()),
        "hole_inside_front": bool(np.all(front_visible[hole])),
        "outside_hole_unchanged": bool(np.array_equal(completed_rgb[~hole], rgb[~hole])),
        "artifacts": {
            "source": str(source_out),
            "union_foreground": str(union_out),
            "rear_visible": str(rear_out),
            "front_visible": str(front_out),
            "rear_mask": str(rear_mask_out),
            "front_mask": str(front_mask_out),
            "overlap_hole": str(hole_out),
            "inpaint_context": str(context_out),
            "rear_lama_raw": str(raw_lama_out),
            "rear_lama_completed": str(completed_out),
            "recomposite": str(recomposite_out),
            "comparison": str(comparison_out),
        },
    }
    report_path = output_dir / "report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("wrote", comparison_out)
    print(json.dumps({key: value for key, value in report.items() if key != "artifacts"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
