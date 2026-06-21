import json
from pathlib import Path
import unittest

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
ASSET_DIR = ROOT / "assets" / "poolside_redo"
MANIFEST = ASSET_DIR / "stage1_manifest.json"


class PoolsideRedoStage1AssetsTest(unittest.TestCase):
    def load_manifest(self):
        self.assertTrue(MANIFEST.exists(), f"missing {MANIFEST}")
        return json.loads(MANIFEST.read_text(encoding="utf-8"))

    def test_manifest_and_qa_outputs_exist(self):
        data = self.load_manifest()
        self.assertEqual("safe_generated_poolside_rhythm", data["asset_mode"])
        for key in ("source", "clean_background", "qa_contact_sheet"):
            path = ROOT / data[key]
            self.assertTrue(path.exists(), f"missing {key}: {path}")
        self.assertGreaterEqual(len(data["parts"]), 9)
        self.assertEqual(set(data["part_order"]), set(data["parts"].keys()))

    def test_parts_are_cropped_and_have_pivots(self):
        data = self.load_manifest()
        canvas_w, canvas_h = data["canvas"]
        for name, record in data["parts"].items():
            with self.subTest(part=name):
                path = ROOT / record["path"]
                self.assertTrue(path.exists(), f"missing part png: {path}")
                image = Image.open(path).convert("RGBA")
                self.assertEqual(tuple(record["size"]), image.size)
                self.assertLess(image.width, canvas_w)
                self.assertLess(image.height, canvas_h)
                self.assertGreater(record["alpha_px"], 1_000)
                self.assertEqual(image.getchannel("A").getbbox(), (0, 0, image.width, image.height))
                pivot_x, pivot_y = record["pivot"]
                self.assertGreaterEqual(pivot_x, 0)
                self.assertGreaterEqual(pivot_y, 0)
                self.assertLessEqual(pivot_x, canvas_w)
                self.assertLessEqual(pivot_y, canvas_h)

    def test_background_is_not_blank(self):
        data = self.load_manifest()
        image = Image.open(ROOT / data["clean_background"]).convert("RGB")
        self.assertEqual(tuple(data["canvas"]), image.size)
        colors = image.resize((64, 96)).getcolors(maxcolors=10_000)
        self.assertIsNotNone(colors)
        self.assertGreater(len(colors), 20)


if __name__ == "__main__":
    unittest.main()
