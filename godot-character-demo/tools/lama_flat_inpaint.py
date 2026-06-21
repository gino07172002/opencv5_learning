from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _load_cv2():
    root = Path(r"D:\opencv5\opencv\build\python")
    if root.is_dir() and str(root) not in sys.path:
        sys.path.insert(0, str(root))
    import cv2

    return cv2


cv2 = _load_cv2()

DEFAULT_CONFIG = Path(__file__).with_name("lama_inpaint_cases.json")
DEFAULT_MODEL = Path(__file__).resolve().parents[1] / "models" / "lama_fp32.onnx"


def ellipse_mask(
    shape: tuple[int, int],
    ellipse: tuple[float, float, float, float, float],
) -> np.ndarray:
    height, width = shape
    center_x, center_y, radius_x, radius_y, angle = ellipse
    mask = np.zeros((height, width), dtype=np.uint8)
    cv2.ellipse(
        mask,
        (round(center_x), round(center_y)),
        (max(1, round(radius_x)), max(1, round(radius_y))),
        float(angle),
        0,
        360,
        255,
        -1,
        cv2.LINE_AA,
    )
    return mask > 127


def tapered_capsule_mask(
    shape: tuple[int, int],
    start: tuple[float, float],
    end: tuple[float, float],
    radius_start: float,
    radius_end: float,
    clip_mask: np.ndarray | None = None,
) -> np.ndarray:
    height, width = shape
    start_v = np.asarray(start, dtype=np.float32)
    end_v = np.asarray(end, dtype=np.float32)
    direction = end_v - start_v
    length = float(np.linalg.norm(direction))
    if length <= 1e-6:
        raise ValueError("capsule endpoints must be different")
    normal = np.array([-direction[1], direction[0]], dtype=np.float32) / length
    polygon = np.asarray(
        [
            start_v + normal * radius_start,
            end_v + normal * radius_end,
            end_v - normal * radius_end,
            start_v - normal * radius_start,
        ],
        dtype=np.int32,
    )
    mask = np.zeros((height, width), dtype=np.uint8)
    cv2.fillConvexPoly(mask, polygon, 255, lineType=cv2.LINE_AA)
    cv2.circle(
        mask,
        tuple(np.round(start_v).astype(int)),
        max(1, round(radius_start)),
        255,
        -1,
        cv2.LINE_AA,
    )
    cv2.circle(
        mask,
        tuple(np.round(end_v).astype(int)),
        max(1, round(radius_end)),
        255,
        -1,
        cv2.LINE_AA,
    )
    result = mask > 127
    if clip_mask is not None:
        if clip_mask.shape != result.shape:
            raise ValueError("clip mask shape does not match capsule shape")
        result &= clip_mask.astype(bool)
    return result


def sample_median_color(
    rgb: np.ndarray,
    sample_mask: np.ndarray,
    alpha: np.ndarray | None = None,
) -> np.ndarray:
    valid = sample_mask.astype(bool)
    if alpha is not None:
        valid &= alpha > 16
    pixels = rgb[valid]
    if pixels.size == 0:
        raise ValueError("skin sample mask contains no visible pixels")
    return np.median(pixels, axis=0).round().astype(np.uint8)


def flat_fill(rgb: np.ndarray, hole: np.ndarray, color: np.ndarray) -> np.ndarray:
    result = rgb.copy()
    result[hole.astype(bool)] = np.asarray(color, dtype=np.uint8)
    return result


def composite_hole(
    original: np.ndarray,
    generated: np.ndarray,
    hole: np.ndarray,
) -> np.ndarray:
    if original.shape != generated.shape:
        raise ValueError("original and generated images must have the same shape")
    result = original.copy()
    result[hole.astype(bool)] = generated[hole.astype(bool)]
    return result


def prepare_lama_inputs(
    rgb: np.ndarray,
    hole: np.ndarray,
    size: int = 512,
) -> tuple[np.ndarray, np.ndarray]:
    resized_rgb = cv2.resize(rgb, (size, size), interpolation=cv2.INTER_LINEAR)
    resized_mask = cv2.resize(
        hole.astype(np.uint8),
        (size, size),
        interpolation=cv2.INTER_NEAREST,
    )
    image_input = resized_rgb.astype(np.float32) / 255.0
    image_input = np.transpose(image_input, (2, 0, 1))[None, ...]
    mask_input = (resized_mask > 0).astype(np.float32)[None, None, ...]
    return image_input, mask_input


def run_lama_session(session, rgb: np.ndarray, hole: np.ndarray) -> np.ndarray:
    image_input, mask_input = prepare_lama_inputs(rgb, hole)
    inputs = session.get_inputs()
    if len(inputs) != 2:
        raise ValueError(f"LaMa session must have two inputs, found {len(inputs)}")

    by_name = {item.name.lower(): item.name for item in inputs}
    image_name = next(
        (value for key, value in by_name.items() if "image" in key or "img" in key),
        inputs[0].name,
    )
    mask_name = next(
        (value for key, value in by_name.items() if "mask" in key),
        inputs[1].name,
    )
    output = session.run(None, {image_name: image_input, mask_name: mask_input})[0]
    generated = np.asarray(output)[0]
    if generated.shape[0] == 3:
        generated = np.transpose(generated, (1, 2, 0))
    if float(np.nanmax(generated)) <= 1.5:
        generated = generated * 255.0
    generated = np.clip(generated, 0.0, 255.0).round().astype(np.uint8)
    generated = cv2.resize(
        generated,
        (rgb.shape[1], rgb.shape[0]),
        interpolation=cv2.INTER_CUBIC,
    )
    return composite_hole(rgb, generated, hole)


def lab_color_distance(color_a: np.ndarray, color_b: np.ndarray) -> float:
    pair = np.asarray([[color_a, color_b]], dtype=np.uint8)
    lab = cv2.cvtColor(pair, cv2.COLOR_RGB2LAB).astype(np.float32)[0]
    return float(np.linalg.norm(lab[0] - lab[1]))


def _local_ellipse(
    ellipse: list[float],
    crop: tuple[int, int, int, int],
) -> tuple[float, float, float, float, float]:
    left, top, _, _ = crop
    x, y, rx, ry, angle = ellipse
    return float(x - left), float(y - top), float(rx), float(ry), float(angle)


def _local_point(
    point: list[float],
    crop: tuple[int, int, int, int],
) -> tuple[float, float]:
    left, top, _, _ = crop
    return float(point[0] - left), float(point[1] - top)


def create_case_mask(
    case: dict,
    shape: tuple[int, int],
    crop: tuple[int, int, int, int],
) -> tuple[np.ndarray, str]:
    if "hole_capsule" in case:
        capsule = case["hole_capsule"]
        clip_mask = None
        if "clip_ellipse" in capsule:
            clip_mask = ellipse_mask(
                shape,
                _local_ellipse(capsule["clip_ellipse"], crop),
            )
        return (
            tapered_capsule_mask(
                shape,
                _local_point(capsule["start"], crop),
                _local_point(capsule["end"], crop),
                float(capsule["radius_start"]),
                float(capsule["radius_end"]),
                clip_mask,
            ),
            "capsule",
        )
    if "hole_ellipse" in case:
        return ellipse_mask(shape, _local_ellipse(case["hole_ellipse"], crop)), "ellipse"
    raise ValueError("case needs hole_capsule or hole_ellipse")


def _mask_bounds(mask: np.ndarray) -> list[int]:
    ys, xs = np.where(mask)
    if xs.size == 0:
        return [0, 0, 0, 0]
    return [
        int(xs.min()),
        int(ys.min()),
        int(xs.max()) + 1,
        int(ys.max()) + 1,
    ]


def _save_rgb(path: Path, rgb: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb, "RGB").save(path)


def _save_mask(path: Path, mask: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(mask.astype(np.uint8) * 255, "L").save(path)


def _save_rgba(path: Path, rgb: np.ndarray, alpha: np.ndarray) -> None:
    rgba = np.dstack([rgb, alpha.astype(np.uint8)])
    Image.fromarray(rgba, "RGBA").save(path)


def _comparison_sheet(
    panels: list[tuple[str, np.ndarray]],
    output_path: Path,
) -> None:
    height = max(panel.shape[0] for _, panel in panels)
    width = max(panel.shape[1] for _, panel in panels)
    header = 34
    sheet = Image.new("RGB", (width * len(panels), height + header), (19, 27, 42))
    draw = ImageDraw.Draw(sheet)
    for index, (label, panel) in enumerate(panels):
        image = Image.fromarray(panel, "RGB")
        x = index * width + (width - image.width) // 2
        y = header + (height - image.height) // 2
        sheet.paste(image, (x, y))
        draw.text((index * width + 10, 9), label, fill=(235, 241, 248))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path)


def _mask_overlay(rgb: np.ndarray, hole: np.ndarray) -> np.ndarray:
    overlay = rgb.copy().astype(np.float32)
    tint = np.array([255.0, 40.0, 180.0], dtype=np.float32)
    overlay[hole] = overlay[hole] * 0.35 + tint * 0.65
    return np.clip(overlay, 0, 255).astype(np.uint8)


def _masked_input(rgb: np.ndarray, hole: np.ndarray) -> np.ndarray:
    result = rgb.copy()
    result[hole] = 255
    return result


def _create_session(model_path: Path):
    import onnxruntime as ort

    return ort.InferenceSession(
        str(model_path),
        providers=["CPUExecutionProvider"],
    )


def process_case(
    case: dict,
    source_rgb: np.ndarray,
    source_alpha: np.ndarray,
    session,
    output_dir: Path,
) -> dict:
    case_id = str(case["id"])
    crop = tuple(int(value) for value in case["crop"])
    left, top, right, bottom = crop
    rgb = source_rgb[top:bottom, left:right].copy()
    alpha = source_alpha[top:bottom, left:right].copy()
    shape = rgb.shape[:2]

    hole, mask_shape = create_case_mask(case, shape, crop)
    sample = ellipse_mask(shape, _local_ellipse(case["sample_ellipse"], crop))
    extension = ellipse_mask(shape, _local_ellipse(case["extension_ellipse"], crop))
    if not hole.any():
        raise ValueError(case_id + " hole mask is empty")
    skin_color = sample_median_color(rgb, sample, alpha)

    model_input = _masked_input(rgb, hole)
    flat = flat_fill(rgb, hole, skin_color)
    lama = run_lama_session(session, rgb, hole)
    generated_alpha = np.where(extension, 255, alpha).astype(np.uint8)

    input_path = output_dir / f"{case_id}_input.png"
    mask_path = output_dir / f"{case_id}_mask.png"
    flat_path = output_dir / f"{case_id}_flat_fill.png"
    lama_path = output_dir / f"{case_id}_lama.png"
    flat_patch_path = output_dir / f"{case_id}_flat_patch.png"
    lama_patch_path = output_dir / f"{case_id}_lama_patch.png"
    comparison_path = output_dir / f"{case_id}_comparison.png"
    _save_rgb(input_path, model_input)
    _save_mask(mask_path, hole)
    _save_rgba(flat_path, flat, generated_alpha)
    _save_rgba(lama_path, lama, generated_alpha)
    _save_rgba(flat_patch_path, flat, hole.astype(np.uint8) * 255)
    _save_rgba(lama_patch_path, lama, hole.astype(np.uint8) * 255)
    _comparison_sheet(
        [
            ("MASKED INPUT", model_input),
            ("MASK", _mask_overlay(rgb, hole)),
            ("MEDIAN COLOR", flat),
            ("LAMA", lama),
        ],
        comparison_path,
    )

    lama_mean = np.mean(lama[hole], axis=0).round().astype(np.uint8)
    outside_unchanged = bool(np.array_equal(lama[~hole], model_input[~hole]))
    return {
        "id": case_id,
        "mask_shape": mask_shape,
        "mask_bounds": _mask_bounds(hole),
        "hole_pixels": int(hole.sum()),
        "sample_pixels": int((sample & (alpha > 16)).sum()),
        "sample_rgb": skin_color.tolist(),
        "lama_mean_rgb": lama_mean.tolist(),
        "lama_lab_distance": lab_color_distance(skin_color, lama_mean),
        "outside_unchanged": outside_unchanged,
        "fill_opaque": bool(np.all(generated_alpha[hole] == 255)),
        "artifacts": {
            "input": str(input_path),
            "mask": str(mask_path),
            "flat_fill": str(flat_path),
            "lama": str(lama_path),
            "flat_patch": str(flat_patch_path),
            "lama_patch": str(lama_patch_path),
            "comparison": str(comparison_path),
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare flat skin-color fill against LaMa ONNX."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    project_dir = Path(__file__).resolve().parents[1]
    with args.config.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    model_path = args.model.resolve()
    if not model_path.is_file():
        raise SystemExit(
            f"Missing LaMa model: {model_path}\n"
            "Run: python tools/download_lama_model.py"
        )

    source_path = project_dir / config["source"]
    cutout_path = project_dir / config["cutout"]
    output_dir = project_dir / config["output"]
    source_rgb = np.asarray(Image.open(source_path).convert("RGB"))
    source_alpha = np.asarray(Image.open(cutout_path).convert("RGBA"))[:, :, 3]
    session = _create_session(model_path)
    report = {
        "model": str(model_path),
        "source": str(source_path),
        "cases": [
            process_case(
                case,
                source_rgb,
                source_alpha,
                session,
                output_dir,
            )
            for case in config["cases"]
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("wrote", report_path)
    for result in report["cases"]:
        print(
            result["id"],
            "Lab distance=%.2f" % result["lama_lab_distance"],
            result["artifacts"]["comparison"],
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
