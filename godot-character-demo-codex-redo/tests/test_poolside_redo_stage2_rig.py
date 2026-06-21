import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPINE_JSON = ROOT / "assets" / "poolside_redo" / "spine" / "poolside_redo.spine.json"


class PoolsideRedoStage2RigTest(unittest.TestCase):
    def load_rig(self):
        self.assertTrue(SPINE_JSON.exists(), f"missing {SPINE_JSON}")
        return json.loads(SPINE_JSON.read_text(encoding="utf-8"))

    def test_required_bones_and_slots_exist(self):
        data = self.load_rig()
        bones = {bone["name"]: bone for bone in data["bones"]}
        for name in (
            "root",
            "dancer_root",
            "dancer_torso",
            "dancer_head",
            "dancer_left_arm",
            "dancer_right_arm",
            "dancer_left_leg",
            "dancer_right_leg",
            "partner_body",
        ):
            self.assertIn(name, bones)
        self.assertEqual("dancer_root", bones["dancer_torso"]["parent"])
        self.assertEqual("dancer_torso", bones["dancer_head"]["parent"])
        self.assertGreaterEqual(len(data["slots"]), 9)

    def test_attachments_point_to_redo_assets(self):
        data = self.load_rig()
        skin = data["skins"][0]["attachments"]
        for slot_name, slot_attachments in skin.items():
            with self.subTest(slot=slot_name):
                self.assertEqual(1, len(slot_attachments))
                attachment = next(iter(slot_attachments.values()))
                self.assertTrue(attachment["path"].startswith("res://assets/poolside_redo/parts/"))
                self.assertGreater(attachment["width"], 20)
                self.assertGreater(attachment["height"], 20)

    def test_torso_is_mesh_ready_for_stage3_deform(self):
        data = self.load_rig()
        torso = data["skins"][0]["attachments"]["dancer_torso_slot"]["dancer_torso"]
        self.assertEqual("mesh", torso["type"])
        self.assertEqual(8, len(torso["uvs"]))
        self.assertEqual(8, len(torso["vertices"]))
        self.assertEqual([0, 1, 2, 2, 3, 0], torso["triangles"])


if __name__ == "__main__":
    unittest.main()
