import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPINE_JSON = ROOT / "assets" / "poolside_redo" / "spine" / "poolside_redo.spine.json"


class PoolsideRedoStage3MotionTest(unittest.TestCase):
    def load_rig(self):
        self.assertTrue(SPINE_JSON.exists(), f"missing {SPINE_JSON}")
        return json.loads(SPINE_JSON.read_text(encoding="utf-8"))

    def test_four_phases_and_bones_only_exist(self):
        data = self.load_rig()
        animations = data["animations"]
        for name in (
            "phase_1_idle",
            "phase_2_beat",
            "phase_3_fast",
            "phase_4_finale",
            "bones_only_comparison",
        ):
            self.assertIn(name, animations)
            self.assertIn("bones", animations[name])
            self.assertGreater(animations[name]["duration"], 0.0)

    def test_stage0_frequencies_are_carried_into_metadata(self):
        data = self.load_rig()
        self.assertEqual(0.0, data["animations"]["phase_1_idle"]["metadata"]["hz"])
        self.assertAlmostEqual(1.35, data["animations"]["phase_2_beat"]["metadata"]["hz"], places=2)
        self.assertAlmostEqual(1.958, data["animations"]["phase_3_fast"]["metadata"]["hz"], places=3)
        self.assertAlmostEqual(2.498, data["animations"]["phase_4_finale"]["metadata"]["hz"], places=3)

    def test_deform_only_exists_on_mesh_phases(self):
        data = self.load_rig()
        for name in ("phase_1_idle", "phase_2_beat", "phase_3_fast", "phase_4_finale"):
            with self.subTest(animation=name):
                keys = data["animations"][name]["deform"]["default"]["dancer_torso_slot"]["dancer_torso"]
                self.assertEqual(5, len(keys))
                self.assertTrue(any(any(abs(v) > 0 for v in key["vertices"]) for key in keys))
        self.assertNotIn("deform", data["animations"]["bones_only_comparison"])

    def test_motion_has_return_to_rest_loop_keys(self):
        data = self.load_rig()
        for name, anim in data["animations"].items():
            with self.subTest(animation=name):
                root_keys = anim["bones"]["dancer_root"]["translate"]
                self.assertEqual(root_keys[0]["x"], root_keys[-1]["x"])
                self.assertEqual(root_keys[0]["y"], root_keys[-1]["y"])
                self.assertAlmostEqual(root_keys[-1]["time"], anim["duration"], places=3)


if __name__ == "__main__":
    unittest.main()
