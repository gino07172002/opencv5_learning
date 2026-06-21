from __future__ import annotations

import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GIF = Path("D:/EVS_0032_CG_b.gif")
OUT_DIR = ROOT / "docs" / "poolside_redo" / "rhythm"
OUT_JSON = OUT_DIR / "rhythm_verified.json"
OUT_PLOT = OUT_DIR / "rhythm_displacement.png"


def resolve_gif(path: Path = DEFAULT_GIF) -> Path:
    if path.exists():
        return path
    candidates = sorted(Path("D:/").glob("EVS_0032_CG_b*.gif"))
    if not candidates:
        raise FileNotFoundError(f"cannot find rhythm GIF: {path}")
    return candidates[0]


def load_gif_frames(path: Path) -> tuple[list[Image.Image], list[int]]:
    gif = Image.open(path)
    frames: list[Image.Image] = []
    durations: list[int] = []
    for frame in ImageSequence.Iterator(gif):
        frames.append(frame.convert("RGB"))
        durations.append(int(frame.info.get("duration", gif.info.get("duration", 20)) or 20))
    if not frames:
        raise ValueError(f"no frames in {path}")
    return frames, durations


def _gray_pixels(frame: Image.Image, size: tuple[int, int] = (160, 120)) -> list[int]:
    small = frame.resize(size, Image.Resampling.BILINEAR).convert("L")
    return list(small.getdata())


def displacement_samples(frames: list[Image.Image]) -> list[float]:
    if len(frames) == 1:
        return [0.0]
    size = (160, 120)
    grays = [_gray_pixels(frame, size) for frame in frames]
    width, height = size
    samples: list[float] = [0.0]
    for i in range(1, len(grays)):
        prev = grays[i - 1]
        cur = grays[i]
        total = 0.0
        weighted_y = 0.0
        for index, (a, b) in enumerate(zip(prev, cur)):
            weight = abs(float(b) - float(a))
            if weight < 6.0:
                continue
            y = index // width
            total += weight
            weighted_y += weight * y
        if total <= 0.0:
            samples.append(samples[-1])
        else:
            samples.append(weighted_y / total)

    mean = sum(samples) / len(samples)
    centered = [v - mean for v in samples]
    span = max(centered) - min(centered)
    if span <= 1e-6:
        return [0.0 for _ in samples]
    return [round(v / span, 4) for v in centered]


def smooth(values: list[float]) -> list[float]:
    if len(values) < 3:
        return values[:]
    out = []
    for i in range(len(values)):
        a = values[max(0, i - 1)]
        b = values[i]
        c = values[min(len(values) - 1, i + 1)]
        out.append((a + b * 2.0 + c) / 4.0)
    return out


def count_peaks(values: list[float]) -> int:
    smoothed = smooth(values)
    peaks = 0
    for i in range(1, len(smoothed) - 1):
        if smoothed[i] > smoothed[i - 1] and smoothed[i] >= smoothed[i + 1]:
            if smoothed[i] > 0.08:
                peaks += 1
    return peaks


def conservative_phase_hz(loop_ms: int, samples: list[float]) -> tuple[float, dict[str, dict]]:
    peaks = max(1, count_peaks(samples))
    loop_sec = max(loop_ms / 1000.0, 0.001)
    measured_hz = peaks / loop_sec
    # The GIF can include sub-frame smear/jitter. Use measured value as an upper
    # bound, then choose readable game rhythms instead of copying noisy peaks.
    base = min(max(measured_hz * 0.45, 1.35), 2.2)
    speedup = min(base * 1.45, 3.2)
    climax = min(base * 1.85, 4.2)
    phases = {
        "phase_1_setup": {
            "beat_hz": 0.0,
            "motion_amp": 0.0,
            "ease": "ease_in_out",
            "desc": "rest/setup pose; no repeated beat motion",
        },
        "phase_2_steady": {
            "beat_hz": round(base, 3),
            "motion_amp": 1.0,
            "ease": "sine_readable",
            "desc": "steady readable loop based on verified rhythm upper bound",
        },
        "phase_3_fast": {
            "beat_hz": round(speedup, 3),
            "motion_amp": 0.78,
            "ease": "sine_readable",
            "desc": "faster but still readable; shorter stroke",
        },
        "phase_4_peak": {
            "beat_hz": round(climax, 3),
            "motion_amp": 0.6,
            "ease": "sine_then_hold",
            "desc": "fastest phase with hold; capped below noisy GIF peak rate",
        },
    }
    return round(measured_hz, 3), phases


def save_plot(samples: list[float], out_path: Path) -> None:
    width, height = 720, 260
    margin = 30
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((margin, margin, width - margin, height - margin), outline=(210, 210, 210))
    if len(samples) > 1:
        points = []
        for i, value in enumerate(samples):
            x = margin + (width - margin * 2) * i / (len(samples) - 1)
            y = height * 0.5 - value * (height - margin * 2) * 0.85
            points.append((x, y))
        draw.line(points, fill=(30, 90, 220), width=3)
        for point in points:
            draw.ellipse((point[0] - 3, point[1] - 3, point[0] + 3, point[1] + 3), fill=(30, 90, 220))
    draw.text((margin, 8), "Verified GIF displacement samples (normalized)", fill=(20, 20, 20))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path)


def analyze(path: Path = DEFAULT_GIF) -> dict:
    gif_path = resolve_gif(path)
    frames, durations = load_gif_frames(gif_path)
    samples = displacement_samples(frames)
    loop_ms = int(sum(durations))
    measured_hz, phases = conservative_phase_hz(loop_ms, samples)
    save_plot(samples, OUT_PLOT)
    return {
        "status": "verified_from_gif",
        "source": str(gif_path).replace("\\", "/"),
        "source_exists": gif_path.exists(),
        "frames": len(frames),
        "loop_ms": loop_ms,
        "frame_durations_ms": durations,
        "measured": {
            "method": "center-of-motion from adjacent GIF frame differences",
            "peak_count": count_peaks(samples),
            "raw_peak_hz": measured_hz,
            "displacement_samples": samples,
            "note": "Phase hz values are deliberately capped below raw noisy GIF peak rate.",
        },
        "phases": phases,
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    data = analyze()
    OUT_JSON.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"wrote {OUT_JSON.relative_to(ROOT)}")
    print(f"wrote {OUT_PLOT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
