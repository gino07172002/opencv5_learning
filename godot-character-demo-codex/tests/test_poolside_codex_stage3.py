import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPINE_JSON = ROOT / "assets" / "poolside_codex" / "spine" / "poolside_codex.spine.json"


class PoolsideCodexStage3Test(unittest.TestCase):
    def load_data(self):
        self.assertTrue(SPINE_JSON.exists(), f"missing generated file: {SPINE_JSON}")
        return json.loads(SPINE_JSON.read_text(encoding="utf-8"))

    def test_four_phase_animations_are_present(self):
        data = self.load_data()
        self.assertEqual(
            {"1_insert", "2_thrust", "3_speedup", "4_climax", "stage3_bones_only"},
            set(data["animations"].keys()),
        )

    def test_piston_tracks_follow_expected_phase_rhythm(self):
        data = self.load_data()
        expectations = {
            "1_insert": (0.0, 0.0),
            "2_thrust": (2.5, 70.0),
            "3_speedup": (4.25, 52.5),
            "4_climax": (6.0, 42.0),
        }
        for clip, (hz, amplitude) in expectations.items():
            with self.subTest(clip=clip):
                meta = data["animations"][clip]["codex_stage3"]
                self.assertAlmostEqual(hz, meta["piston_hz"], places=2)
                self.assertAlmostEqual(amplitude, meta["stroke_px"], places=2)
                keys = data["animations"][clip]["bones"]["male_piston"]["translate"]
                self.assertGreaterEqual(len(keys), 3)
                xs = [k["x"] for k in keys]
                if amplitude == 0.0:
                    self.assertEqual({0.0}, set(xs))
                else:
                    self.assertAlmostEqual(max(xs), amplitude, delta=0.01)
                    self.assertAlmostEqual(min(xs), -amplitude, delta=0.01)

    def test_torso_and_hips_are_meshes_with_deform_timelines(self):
        data = self.load_data()
        attachments = data["skins"][0]["attachments"]
        for slot in ("girl_torso", "girl_hips"):
            with self.subTest(slot=slot):
                att = attachments[slot][slot]
                self.assertEqual("mesh", att["type"])
                self.assertGreater(len(att["vertices"]), 40)
                self.assertGreater(len(att["triangles"]), 20)

        for clip in ("2_thrust", "3_speedup", "4_climax"):
            with self.subTest(clip=clip):
                deform = data["animations"][clip]["deform"]["default"]
                for slot in ("girl_torso", "girl_hips"):
                    keys = deform[slot][slot]
                    self.assertGreaterEqual(len(keys), 3)
                    self.assertTrue(
                        any(any(abs(v) > 0.01 for v in key["vertices"]) for key in keys),
                        f"{clip} {slot} deform keys should include non-zero offsets",
                    )

    def test_bones_only_comparison_has_no_deform_tracks(self):
        data = self.load_data()
        anim = data["animations"]["stage3_bones_only"]
        self.assertIn("bones", anim)
        self.assertNotIn("deform", anim)
        self.assertIn("male_piston", anim["bones"])


if __name__ == "__main__":
    unittest.main()
