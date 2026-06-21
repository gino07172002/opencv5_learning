from __future__ import annotations

from dataclasses import dataclass


MIN_W = 180
MIN_H = 140
DEFAULT_W = 280
DEFAULT_H = 300
MARGIN = 20


@dataclass(frozen=True)
class PreviewRect:
    x: int
    y: int
    w: int
    h: int


def fit_size(src_w: int, src_h: int, max_w: int, max_h: int) -> tuple[int, int]:
    if src_w <= 0 or src_h <= 0 or max_w <= 0 or max_h <= 0:
        return (1, 1)
    scale = min(max_w / src_w, max_h / src_h)
    return (max(1, round(src_w * scale)), max(1, round(src_h * scale)))


def default_rect(container_w: int, container_h: int) -> PreviewRect:
    margin = min(MARGIN, max(0, min(container_w, container_h) // 15))
    w = min(DEFAULT_W, max(1, container_w - margin * 2))
    h = min(DEFAULT_H, max(1, container_h - margin * 2))
    return PreviewRect(
        x=max(0, container_w - w - margin),
        y=max(0, container_h - h - margin),
        w=w,
        h=h,
    )


def clamp_rect(
    rect: PreviewRect,
    container_w: int,
    container_h: int,
    min_w: int = MIN_W,
    min_h: int = MIN_H,
) -> PreviewRect:
    max_w = max(1, container_w)
    max_h = max(1, container_h)
    w = min(max(rect.w, min(min_w, max_w)), max_w)
    h = min(max(rect.h, min(min_h, max_h)), max_h)
    x = min(max(0, rect.x), max(0, container_w - w))
    y = min(max(0, rect.y), max(0, container_h - h))
    return PreviewRect(x=x, y=y, w=w, h=h)


def move_rect(
    rect: PreviewRect,
    dx: int,
    dy: int,
    container_w: int,
    container_h: int,
) -> PreviewRect:
    return clamp_rect(
        PreviewRect(x=rect.x + dx, y=rect.y + dy, w=rect.w, h=rect.h),
        container_w,
        container_h,
    )


def resize_rect(
    rect: PreviewRect,
    dw: int,
    dy: int,
    container_w: int,
    container_h: int,
) -> PreviewRect:
    max_w = max(1, container_w - rect.x)
    max_h = max(1, container_h - rect.y)
    min_w = min(MIN_W, max_w)
    min_h = min(MIN_H, max_h)
    return PreviewRect(
        x=max(0, min(rect.x, max(0, container_w - min_w))),
        y=max(0, min(rect.y, max(0, container_h - min_h))),
        w=min(max(rect.w + dw, min_w), max_w),
        h=min(max(rect.h + dy, min_h), max_h),
    )
