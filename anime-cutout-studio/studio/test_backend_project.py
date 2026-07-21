from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

from studio.backend import Character, Studio


class ProjectRoundTripTests(unittest.TestCase):
    def test_load_image_reads_unicode_windows_paths(self) -> None:
        image = np.zeros((6, 8, 3), dtype=np.uint8)
        image[:, :, 2] = 200
        studio = Studio()

        with tempfile.TemporaryDirectory(prefix="\u6e2c\u8a66\u8def\u5f91_") as tmp:
            path = Path(tmp) / "\u5716\u7247.png"
            path.write_bytes(studio._encode_png(image))

            try:
                loaded = studio.load_image(path)
            except ValueError as err:
                self.fail(f"load_image should read Unicode paths: {err}")

        self.assertTrue(np.array_equal(loaded, image))
        self.assertEqual(studio.source_path, str(path))

    def test_save_and_load_project_restores_image_characters_masks_and_hole(self) -> None:
        studio = Studio()
        studio.image_bgr = np.zeros((12, 16, 3), dtype=np.uint8)
        studio.image_bgr[:, :, 0] = 40
        prob = np.zeros((12, 16), dtype=np.float32)
        prob[2:8, 3:10] = 0.75
        studio.characters = [
            Character(
                index=3,
                box=(2, 1, 11, 9),
                pos_points=[(4, 5)],
                neg_points=[(8, 6)],
                prob=prob,
                source="manual",
                face_box=(3, 2, 7, 6),
                gender="female",
                gender_conf=0.91,
                use_matte=False,
                name="hero",
            )
        ]
        hole = np.zeros((12, 16), dtype=bool)
        hole[5:7, 6:9] = True

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "case.acstudio"
            studio.save_project(path, hole=hole)

            loaded = Studio()
            loaded_hole = loaded.load_project(path)

        self.assertEqual(loaded.image_bgr.shape, studio.image_bgr.shape)
        self.assertTrue(np.array_equal(loaded.image_bgr, studio.image_bgr))
        self.assertEqual(len(loaded.characters), 1)
        ch = loaded.characters[0]
        self.assertEqual(ch.index, 3)
        self.assertEqual(ch.name, "hero")
        self.assertEqual(ch.box, (2, 1, 11, 9))
        self.assertEqual(ch.pos_points, [(4, 5)])
        self.assertEqual(ch.neg_points, [(8, 6)])
        self.assertEqual(ch.face_box, (3, 2, 7, 6))
        self.assertEqual(ch.gender, "female")
        self.assertFalse(ch.use_matte)
        self.assertTrue(np.allclose(ch.prob[2:8, 3:10], 0.75, atol=1 / 255))
        self.assertTrue(np.array_equal(loaded_hole, hole))


class PointDeletionTests(unittest.TestCase):
    def test_remove_nearest_point_removes_closest_positive_or_negative_point(self) -> None:
        ch = Character(
            index=1,
            box=(0, 0, 20, 20),
            pos_points=[(2, 2), (12, 12)],
            neg_points=[(5, 5)],
        )

        removed = ch.remove_nearest_point(6, 5, max_distance=4)

        self.assertEqual(removed, ("negative", (5, 5)))
        self.assertEqual(ch.pos_points, [(2, 2), (12, 12)])
        self.assertEqual(ch.neg_points, [])

    def test_remove_nearest_point_keeps_points_when_none_are_close(self) -> None:
        ch = Character(index=1, box=(0, 0, 20, 20), pos_points=[(2, 2)])

        removed = ch.remove_nearest_point(18, 18, max_distance=4)

        self.assertIsNone(removed)
        self.assertEqual(ch.pos_points, [(2, 2)])


class LabelMapTests(unittest.TestCase):
    def test_label_map_uses_character_indexes_after_removed_entries(self) -> None:
        studio = Studio()
        studio.image_bgr = np.zeros((8, 8, 3), dtype=np.uint8)
        prob = np.zeros((8, 8), dtype=np.float32)
        prob[2:6, 2:6] = 0.9
        studio.characters = [Character(index=5, box=(1, 1, 7, 7), prob=prob)]

        labels = studio.label_map()

        self.assertEqual(int(labels[3, 3]), 5)
        self.assertTrue(studio.clean_mask(studio.characters[0])[3, 3])


class FakeClipSeg:
    def __init__(self, heatmap: np.ndarray) -> None:
        self._heatmap = heatmap

    def heatmap(self, _image: np.ndarray, _prompt: str) -> np.ndarray:
        return self._heatmap


class PromptCutStudio(Studio):
    def __init__(self, heatmap: np.ndarray) -> None:
        super().__init__()
        self.image_bgr = np.zeros((8, 8, 3), dtype=np.uint8)
        self._fake_clipseg = FakeClipSeg(heatmap)
        self.added_box = None
        self.added_point = None

    @property
    def clipseg(self):
        return self._fake_clipseg

    def add_character_from_box(self, box, point=None, use_matte=False) -> Character:
        self.added_box = box
        self.added_point = point
        ch = Character(index=1, box=box, pos_points=[point] if point else [])
        self.characters.append(ch)
        return ch


class PromptCutProgressTests(unittest.TestCase):
    def test_cut_by_prompt_reports_progress_steps(self) -> None:
        heatmap = np.zeros((4, 4), dtype=np.float32)
        heatmap[1:3, 1:3] = 0.8
        studio = PromptCutStudio(heatmap)
        events: list[str] = []

        ch = studio.cut_by_prompt("a sword", progress=events.append)

        self.assertIs(ch, studio.characters[0])
        self.assertEqual(ch.source, "clipseg")
        self.assertEqual(studio.added_box, (2, 2, 6, 6))
        self.assertIn('Loading CLIPSeg for "a sword"...', events)
        self.assertIn('Searching image for "a sword"...', events)
        self.assertIn("Cutting the new object with SAM2...", events)

    def test_cut_by_prompt_reports_no_match_before_raising(self) -> None:
        heatmap = np.full((4, 4), 0.05, dtype=np.float32)
        studio = PromptCutStudio(heatmap)
        events: list[str] = []

        with self.assertRaisesRegex(ValueError, 'couldn\'t find "a crown"'):
            studio.cut_by_prompt("a crown", progress=events.append)

        self.assertIn('No confident match for "a crown" (max match 0.05).', events)


class InpaintChangeTests(unittest.TestCase):
    def test_inpaint_mean_change_only_counts_masked_pixels(self) -> None:
        before = np.zeros((4, 4, 3), dtype=np.uint8)
        after = before.copy()
        after[:, :] = 200
        after[1:3, 1:3] = 10
        hole = np.zeros((4, 4), dtype=bool)
        hole[1:3, 1:3] = True

        change = Studio.inpaint_mean_change(before, after, hole)

        self.assertEqual(change, 10.0)

    def test_inpaint_mean_change_is_zero_when_masked_pixels_do_not_change(self) -> None:
        before = np.full((4, 4, 3), 255, dtype=np.uint8)
        after = before.copy()
        after[0, 0] = 0
        hole = np.zeros((4, 4), dtype=bool)
        hole[1:3, 1:3] = True

        change = Studio.inpaint_mean_change(before, after, hole)

        self.assertEqual(change, 0.0)


def _studio_with_image(h: int = 20, w: int = 20) -> Studio:
    st = Studio()
    st.image_bgr = np.zeros((h, w, 3), dtype=np.uint8)
    st._fg_prob = None
    st._save_active()
    return st


def _char(index: int, prob_slice, h: int = 20, w: int = 20, **kw) -> Character:
    prob = np.zeros((h, w), dtype=np.float32)
    prob[prob_slice] = 1.0
    return Character(index=index, box=(0, 0, w, h), prob=prob, **kw)


class MergeBackTests(unittest.TestCase):
    """Regression: merge_back must keep an isolated character's part tree even
    when its index clashes with an existing main character (it reindexes)."""

    def test_merge_back_preserves_parts_on_index_clash(self) -> None:
        from studio.backend import Part

        st = _studio_with_image()
        a = _char(1, (slice(None), slice(0, 10)), name="A")
        st.characters = [a]
        head = Part(name="head", box=(0, 0, 5, 5))
        head.prob = np.zeros((20, 20), np.float32)
        head.prob[:5, :5] = 1.0
        st.parts = {1: [head]}
        st._save_active()

        st.isolate_character(a)
        # Put a NEW character at index 1 on main so the merge collides.
        st.set_active(0)
        st.characters = [_char(1, (slice(None), slice(15, 20)), name="N")]
        st._save_active()

        iso = next(w for w in st.workspaces if not w.is_main)
        st.merge_back(iso)

        merged = next(c for c in st.main.characters if c.name == "A")
        self.assertNotEqual(merged.index, 1)            # got reindexed
        parts = st.main.parts.get(merged.index, [])
        self.assertEqual([p.name for p in parts], ["head"])   # parts survived


class IsolateForbidTests(unittest.TestCase):
    """Regression: a part's positive-point override may beat the parent/matte
    clip but must NOT reach onto another character (segment_part forbid)."""

    def test_pos_override_does_not_cross_into_other_character(self) -> None:
        import types

        from studio.backend import Part

        st = Studio()
        st.image_bgr = np.zeros((20, 40, 3), dtype=np.uint8)
        st._fg_prob = None
        g = _char(1, (slice(None), slice(0, 20)), h=20, w=40, name="G")
        m = _char(2, (slice(None), slice(20, 40)), h=20, w=40, name="M")
        st.characters = [g, m]
        st._save_active()

        # worst case: SAM returns all-ones, and a positive click sits on M.
        st._encoded = types.SimpleNamespace(
            prompt=lambda *a, **k: types.SimpleNamespace(
                prob=np.ones((20, 40), np.float32)))
        part = Part(name="hand", box=(0, 0, 20, 20), pos_points=[(30, 10)])

        st.segment_part(part, st._clip_mask_for(g, None),
                        st._other_character_mask(g))

        self.assertEqual(int((part.prob[:, 20:] > 0.5).sum()), 0)   # nothing on M


class EncodedDirtyTests(unittest.TestCase):
    """Regression: invalidate_image_caches must drop BOTH the SAM2 encoding and
    the image-dependent foreground matte (else a re-segment uses a stale matte).
    Tests the production method App._encoded_dirty delegates to."""

    def test_invalidate_image_caches_drops_encoded_and_fg_prob(self) -> None:
        st = _studio_with_image()
        st._encoded = "stale-encoding"
        st._fg_prob = np.ones((20, 20), np.float32)

        st.invalidate_image_caches()

        self.assertIsNone(st._encoded)
        self.assertIsNone(st._fg_prob)


class SavePsdGuardTests(unittest.TestCase):
    """Regression: has_exportable_characters (the Save-PSD guard) must see
    characters on ANY workspace, not just the active one."""

    def test_has_exportable_characters_sees_isolated_workspace(self) -> None:
        st = _studio_with_image()
        self.assertFalse(st.has_exportable_characters())   # nothing yet

        a = _char(1, (slice(None), slice(0, 10)), name="A")
        st.characters = [a]
        st._save_active()

        st.isolate_character(a)
        st.set_active(0)                                # Main is now empty + active

        self.assertEqual(len(st.characters), 0)        # active workspace empty
        self.assertTrue(st.has_exportable_characters())  # but guard still sees A


class ExportRestoreActiveTests(unittest.TestCase):
    """Regression: export_parts_psd switches the active workspace per workspace
    and must restore the original active index even if export fails midway."""

    def test_export_restores_active_index_on_exception(self) -> None:
        from studio import psd_export

        st = _studio_with_image(10, 10)
        a = _char(1, (slice(None), slice(0, 5)), h=10, w=10, name="A")
        b = _char(2, (slice(None), slice(5, 10)), h=10, w=10, name="B")
        st.characters = [a, b]
        st._save_active()
        st.isolate_character(a)
        st.set_active(0)
        keep = st.active_idx

        calls = {"n": 0}
        original = st.cutout_rgba

        def boom(ch, soft=True):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("boom")
            return original(ch, soft=soft)

        st.cutout_rgba = boom
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):
                psd_export.export_parts_psd(st, Path(tmp) / "x.psd")

        self.assertEqual(st.active_idx, keep)


if __name__ == "__main__":
    unittest.main()
