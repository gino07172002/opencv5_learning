import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
RHYTHM_JSON = ROOT / "docs" / "poolside_redo" / "rhythm" / "rhythm_verified.json"
RHYTHM_PLOT = ROOT / "docs" / "poolside_redo" / "rhythm" / "rhythm_displacement.png"


class PoolsideRedoRhythmTest(unittest.TestCase):
    def load_rhythm(self):
        self.assertTrue(RHYTHM_JSON.exists(), f"missing {RHYTHM_JSON}")
        return json.loads(RHYTHM_JSON.read_text(encoding="utf-8"))

    def test_verified_rhythm_artifacts_exist(self):
        data = self.load_rhythm()
        self.assertTrue(RHYTHM_PLOT.exists(), f"missing {RHYTHM_PLOT}")
        self.assertEqual("verified_from_gif", data["status"])
        self.assertTrue(data["source_exists"])

    def test_gif_timing_and_displacement_are_recorded(self):
        data = self.load_rhythm()
        self.assertGreaterEqual(data["frames"], 10)
        self.assertGreater(data["loop_ms"], 100)
        samples = data["measured"]["displacement_samples"]
        self.assertEqual(data["frames"], len(samples))
        self.assertGreater(max(samples) - min(samples), 0.1)

    def test_phase_frequencies_are_conservative_and_ordered(self):
        data = self.load_rhythm()
        phases = data["phases"]
        self.assertEqual(["phase_1_setup", "phase_2_steady", "phase_3_fast", "phase_4_peak"], list(phases.keys()))
        hz = [float(phases[k]["beat_hz"]) for k in phases]
        self.assertEqual(0.0, hz[0])
        self.assertGreater(hz[1], 0.5)
        self.assertLessEqual(hz[1], 3.0)
        self.assertGreater(hz[2], hz[1])
        self.assertLessEqual(hz[2], 4.5)
        self.assertGreater(hz[3], hz[2])
        self.assertLessEqual(hz[3], 5.5)


if __name__ == "__main__":
    unittest.main()
