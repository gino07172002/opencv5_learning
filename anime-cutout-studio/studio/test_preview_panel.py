from __future__ import annotations

import unittest

from studio.preview_panel import (
    PreviewRect,
    clamp_rect,
    default_rect,
    fit_size,
    move_rect,
    resize_rect,
)


class PreviewPanelGeometryTests(unittest.TestCase):
    def test_default_rect_sits_near_bottom_right_with_margin(self) -> None:
        rect = default_rect(container_w=1000, container_h=700)

        self.assertEqual(rect, PreviewRect(x=700, y=380, w=280, h=300))

    def test_default_rect_shrinks_for_small_canvas(self) -> None:
        rect = default_rect(container_w=240, container_h=180)

        self.assertEqual(rect, PreviewRect(x=12, y=12, w=216, h=156))

    def test_move_rect_is_clamped_to_container(self) -> None:
        rect = PreviewRect(x=700, y=380, w=280, h=300)

        moved = move_rect(rect, dx=500, dy=500, container_w=1000, container_h=700)

        self.assertEqual(moved, PreviewRect(x=720, y=400, w=280, h=300))

    def test_resize_rect_keeps_minimum_and_container_bounds(self) -> None:
        rect = PreviewRect(x=720, y=400, w=280, h=300)

        larger = resize_rect(rect, dw=200, dy=200, container_w=1000, container_h=700)
        smaller = resize_rect(rect, dw=-500, dy=-500, container_w=1000, container_h=700)

        self.assertEqual(larger, PreviewRect(x=720, y=400, w=280, h=300))
        self.assertEqual(smaller, PreviewRect(x=720, y=400, w=180, h=140))

    def test_clamp_rect_handles_container_smaller_than_minimum(self) -> None:
        rect = clamp_rect(
            PreviewRect(x=50, y=50, w=280, h=300),
            container_w=120,
            container_h=90,
        )

        self.assertEqual(rect, PreviewRect(x=0, y=0, w=120, h=90))

    def test_fit_size_preserves_aspect_ratio_inside_bounds(self) -> None:
        self.assertEqual(fit_size(src_w=400, src_h=200, max_w=180, max_h=140), (180, 90))
        self.assertEqual(fit_size(src_w=100, src_h=300, max_w=180, max_h=140), (47, 140))


if __name__ == "__main__":
    unittest.main()
