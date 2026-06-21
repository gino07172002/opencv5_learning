from __future__ import annotations

import unittest

import numpy as np

from tools.overlap_character_lama import (
    _checkerboard,
    box_mask,
    build_inpaint_context_mask,
    estimate_hidden_region,
    expand_box,
    largest_connected_component,
    palette_constrained_fill,
    resolve_mask_conflicts,
)


class MaskHelperTests(unittest.TestCase):
    def test_checkerboard_supports_alpha_compositing(self) -> None:
        image = _checkerboard((32, 24))

        self.assertEqual(image.mode, "RGBA")

    def test_box_mask_is_clipped_to_image(self) -> None:
        mask = box_mask((20, 30), (-5, 4, 18, 12))

        self.assertEqual(mask.shape, (20, 30))
        self.assertEqual(mask.dtype, np.bool_)
        self.assertEqual(int(mask.sum()), 13 * 12)

    def test_expand_box_grows_on_every_side(self) -> None:
        expanded = expand_box((10, 20, 100, 50), 0.2)
        left_only = expand_box(
            (10, 20, 100, 50),
            0.2,
            sides=(True, False, False, False),
        )

        self.assertEqual(expanded, (-10, 10, 140, 70))
        self.assertEqual(left_only, (-10, 20, 120, 50))

    def test_resolve_mask_conflicts_produces_disjoint_foreground_masks(self) -> None:
        foreground = np.zeros((40, 60), dtype=bool)
        foreground[5:35, 5:55] = True
        rear = foreground & box_mask(foreground.shape, (4, 4, 35, 32))
        front = foreground & box_mask(foreground.shape, (24, 4, 34, 32))

        rear_out, front_out = resolve_mask_conflicts(
            rear,
            front,
            foreground,
            rear_center=(16, 20),
            front_center=(45, 20),
        )

        self.assertFalse((rear_out & front_out).any())
        self.assertFalse((rear_out & ~foreground).any())
        self.assertFalse((front_out & ~foreground).any())
        self.assertTrue(rear_out.any())
        self.assertTrue(front_out.any())
        self.assertFalse(rear_out[20, 30])
        self.assertTrue(front_out[20, 30])

    def test_largest_connected_component_removes_detached_noise(self) -> None:
        mask = np.zeros((40, 50), dtype=bool)
        mask[5:30, 5:25] = True
        mask[34:37, 40:45] = True

        cleaned = largest_connected_component(mask)

        self.assertEqual(int(cleaned.sum()), 25 * 20)
        self.assertTrue(cleaned[10, 10])
        self.assertFalse(cleaned[35, 42])


class HiddenRegionTests(unittest.TestCase):
    def test_hidden_region_stays_near_front_rear_contact(self) -> None:
        rear = np.zeros((80, 100), dtype=bool)
        rear[15:70, 10:52] = True
        front = np.zeros((80, 100), dtype=bool)
        front[18:68, 48:90] = True

        hole = estimate_hidden_region(
            rear,
            front,
            direction=(1.0, 0.1),
            extension_pixels=12,
            contact_radius=8,
        )

        self.assertTrue(hole.any())
        self.assertFalse((hole & rear).any())
        self.assertFalse((hole & ~front).any())
        self.assertLess(int(hole.sum()), int(rear.sum() * 0.05))

    def test_inpaint_context_expands_only_into_front_layer(self) -> None:
        front = np.zeros((60, 80), dtype=bool)
        front[10:50, 35:70] = True
        hole = np.zeros_like(front)
        hole[20:40, 35:38] = True

        context = build_inpaint_context_mask(hole, front)

        self.assertTrue(np.all(context[hole]))
        self.assertFalse((context & ~front).any())
        self.assertGreater(int(context.sum()), int(hole.sum()))
        self.assertTrue(np.array_equal(context, front))

    def test_palette_constraint_replaces_cross_character_color_spill(self) -> None:
        original = np.zeros((20, 30, 3), dtype=np.uint8)
        original[:, :12] = [30, 80, 180]
        visible = np.zeros((20, 30), dtype=bool)
        visible[:, :12] = True
        hole = np.zeros((20, 30), dtype=bool)
        hole[4:16, 12:18] = True
        generated = original.copy()
        generated[hole] = [235, 150, 120]

        constrained, replaced = palette_constrained_fill(
            original,
            generated,
            visible,
            hole,
            max_lab_distance=20.0,
        )

        self.assertEqual(replaced, int(hole.sum()))
        self.assertTrue(np.all(constrained[hole] == [30, 80, 180]))
        self.assertTrue(np.array_equal(constrained[~hole], original[~hole]))


if __name__ == "__main__":
    unittest.main()
