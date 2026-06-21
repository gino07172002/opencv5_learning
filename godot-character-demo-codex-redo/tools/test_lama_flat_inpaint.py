from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from tools.lama_flat_inpaint import (
    composite_hole,
    create_case_mask,
    ellipse_mask,
    flat_fill,
    prepare_lama_inputs,
    process_case,
    run_lama_session,
    sample_median_color,
    tapered_capsule_mask,
)


class MaskTests(unittest.TestCase):
    def test_ellipse_mask_is_bounded_and_non_empty(self) -> None:
        mask = ellipse_mask((80, 100), (50, 40, 18, 10, 25))

        self.assertEqual(mask.shape, (80, 100))
        self.assertEqual(mask.dtype, np.bool_)
        self.assertGreater(int(mask.sum()), 400)
        self.assertFalse(mask[0].any())
        self.assertFalse(mask[-1].any())

    def test_tapered_capsule_contains_both_endpoints(self) -> None:
        mask = tapered_capsule_mask((100, 120), (25, 50), (90, 50), 14, 8)

        self.assertTrue(mask[50, 25])
        self.assertTrue(mask[50, 90])

    def test_tapered_capsule_follows_segment_axis(self) -> None:
        horizontal = tapered_capsule_mask((120, 120), (20, 60), (100, 60), 12, 12)
        vertical = tapered_capsule_mask((120, 120), (60, 20), (60, 100), 12, 12)

        hy, hx = np.where(horizontal)
        vy, vx = np.where(vertical)
        self.assertGreater(hx.max() - hx.min(), hy.max() - hy.min())
        self.assertGreater(vy.max() - vy.min(), vx.max() - vx.min())

    def test_tapered_capsule_has_wider_start(self) -> None:
        mask = tapered_capsule_mask((100, 120), (25, 50), (95, 50), 18, 7)

        start_width = int(mask[:, 25].sum())
        end_width = int(mask[:, 95].sum())
        self.assertGreater(start_width, end_width + 10)

    def test_tapered_capsule_respects_clip_mask(self) -> None:
        clip = ellipse_mask((100, 120), (60, 50, 30, 20, 0))
        mask = tapered_capsule_mask(
            (100, 120),
            (10, 50),
            (110, 50),
            18,
            18,
            clip,
        )

        self.assertFalse((mask & ~clip).any())
        self.assertTrue(mask.any())

    def test_create_case_mask_converts_source_capsule_to_crop_space(self) -> None:
        case = {
            "hole_capsule": {
                "start": [120, 230],
                "end": [160, 250],
                "radius_start": 12,
                "radius_end": 8,
                "clip_ellipse": [140, 240, 40, 25, 0],
            }
        }
        crop = (100, 200, 200, 300)

        mask, shape_type = create_case_mask(case, (100, 100), crop)

        self.assertEqual(shape_type, "capsule")
        self.assertTrue(mask[30, 20])
        self.assertTrue(mask[50, 60])

    def test_create_case_mask_keeps_ellipse_compatibility(self) -> None:
        case = {"hole_ellipse": [150, 250, 15, 10, 0]}

        mask, shape_type = create_case_mask(case, (100, 100), (100, 200, 200, 300))

        self.assertEqual(shape_type, "ellipse")
        self.assertTrue(mask[50, 50])


class FillTests(unittest.TestCase):
    def test_sample_median_color_ignores_transparent_pixels(self) -> None:
        rgb = np.zeros((4, 4, 3), dtype=np.uint8)
        rgb[1:3, 1:3] = (210, 160, 130)
        mask = np.ones((4, 4), dtype=bool)
        alpha = np.zeros((4, 4), dtype=np.uint8)
        alpha[1:3, 1:3] = 255

        color = sample_median_color(rgb, mask, alpha)

        np.testing.assert_array_equal(color, np.array([210, 160, 130], dtype=np.uint8))

    def test_flat_fill_changes_only_the_hole(self) -> None:
        rgb = np.full((8, 8, 3), 20, dtype=np.uint8)
        hole = np.zeros((8, 8), dtype=bool)
        hole[2:6, 3:5] = True

        filled = flat_fill(rgb, hole, np.array([220, 170, 140], dtype=np.uint8))

        np.testing.assert_array_equal(filled[~hole], rgb[~hole])
        np.testing.assert_array_equal(
            filled[hole],
            np.tile(np.array([[220, 170, 140]], dtype=np.uint8), (int(hole.sum()), 1)),
        )

    def test_composite_hole_preserves_outside_pixels(self) -> None:
        original = np.full((10, 10, 3), 15, dtype=np.uint8)
        generated = np.full((10, 10, 3), 230, dtype=np.uint8)
        hole = np.zeros((10, 10), dtype=bool)
        hole[3:7, 4:8] = True

        result = composite_hole(original, generated, hole)

        np.testing.assert_array_equal(result[~hole], original[~hole])
        np.testing.assert_array_equal(result[hole], generated[hole])


class FakeInput:
    def __init__(self, name: str) -> None:
        self.name = name


class FakeSession:
    def __init__(self) -> None:
        self.feed = None

    def get_inputs(self) -> list[FakeInput]:
        return [FakeInput("image"), FakeInput("mask")]

    def run(self, _outputs, feed):
        self.feed = feed
        image = feed["image"]
        return [np.full_like(image, 191.0, dtype=np.float32)]


class InferenceTests(unittest.TestCase):
    def test_prepare_lama_inputs_uses_expected_shapes_and_ranges(self) -> None:
        rgb = np.full((40, 60, 3), 128, dtype=np.uint8)
        hole = np.zeros((40, 60), dtype=bool)
        hole[10:30, 20:40] = True

        image_input, mask_input = prepare_lama_inputs(rgb, hole)

        self.assertEqual(image_input.shape, (1, 3, 512, 512))
        self.assertEqual(mask_input.shape, (1, 1, 512, 512))
        self.assertEqual(image_input.dtype, np.float32)
        self.assertEqual(mask_input.dtype, np.float32)
        self.assertGreaterEqual(float(image_input.min()), 0.0)
        self.assertLessEqual(float(image_input.max()), 1.0)
        self.assertEqual(set(np.unique(mask_input).tolist()), {0.0, 1.0})

    def test_run_lama_session_preserves_original_outside_hole(self) -> None:
        rgb = np.full((32, 48, 3), 20, dtype=np.uint8)
        hole = np.zeros((32, 48), dtype=bool)
        hole[8:24, 12:36] = True
        session = FakeSession()

        result = run_lama_session(session, rgb, hole)

        self.assertEqual(result.shape, rgb.shape)
        np.testing.assert_array_equal(result[~hole], rgb[~hole])
        self.assertAlmostEqual(float(result[hole].mean()), 191.0, delta=2.0)
        self.assertEqual(session.feed["image"].shape, (1, 3, 512, 512))
        self.assertEqual(session.feed["mask"].shape, (1, 1, 512, 512))

    def test_process_case_sends_original_rgb_to_lama(self) -> None:
        rgb = np.full((100, 100, 3), 64, dtype=np.uint8)
        alpha = np.full((100, 100), 255, dtype=np.uint8)
        session = FakeSession()
        case = {
            "id": "sample",
            "crop": [0, 0, 100, 100],
            "hole_ellipse": [50, 50, 12, 12, 0],
            "sample_ellipse": [20, 20, 8, 8, 0],
            "extension_ellipse": [50, 50, 14, 14, 0],
        }

        with TemporaryDirectory() as temp_dir:
            process_case(case, rgb, alpha, session, Path(temp_dir))

        center_value = float(session.feed["image"][0, :, 256, 256].mean())
        self.assertAlmostEqual(center_value, 64.0 / 255.0, places=2)


if __name__ == "__main__":
    unittest.main()
