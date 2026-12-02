"""Headless simulations: a logical auto-player runs whole games on the engine."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import simulate  # noqa: E402


class SimulationTest(unittest.TestCase):
    def test_easy_expedition_is_winnable(self):
        s = simulate.summary("easy", "expedition", 8, seed0=500)
        self.assertEqual(s["won"], 8, s)
        self.assertEqual(s["stuck"], 0)

    def test_hard_expedition_mostly_winnable(self):
        s = simulate.summary("hard", "expedition", 8, seed0=600)
        self.assertGreaterEqual(s["won"], 6, s)
        self.assertEqual(s["stuck"], 0)

    def test_endless_goes_deep(self):
        s = simulate.summary("easy", "endless", 3, seed0=700)
        self.assertGreaterEqual(s["avg_level"], 9, s)
        self.assertEqual(s["won"], 0)


if __name__ == "__main__":
    unittest.main()
