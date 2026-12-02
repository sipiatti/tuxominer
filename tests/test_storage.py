import json
import os
import unittest
from pathlib import Path

from tests.helpers import TempData
from tuxominer import storage
from tuxominer.engine import Game


class StorageTest(unittest.TestCase):
    def test_location_env_and_xdg(self):
        with TempData() as d:
            self.assertEqual(storage.data_dir(), Path(d))
        old = os.environ.pop("TUXOMINER_DATA_DIR", None)
        try:
            os.environ["XDG_DATA_HOME"] = "/tmp/xdg-x"
            self.assertEqual(storage.data_dir(), Path("/tmp/xdg-x/tuxominer"))
            del os.environ["XDG_DATA_HOME"]
            self.assertEqual(storage.data_dir(), Path.home() / ".local/share/tuxominer")
        finally:
            if old:
                os.environ["TUXOMINER_DATA_DIR"] = old

    def test_save_load_settings_and_game(self):
        with TempData():
            s = storage.Store()
            s.settings["lang"] = "en"
            g = Game("hard", "endless", seed=5)
            s.save_game(g.to_dict())
            s2 = storage.Store()
            self.assertEqual(s2.settings["lang"], "en")
            self.assertEqual(Game.from_dict(s2.current()).board.mines, g.board.mines)

    def test_scores_sorted_and_capped(self):
        with TempData():
            s = storage.Store()
            key = storage.key_of("expedition", "easy")
            self.assertFalse(s.qualifies(key, 0))
            for i in range(15):
                s.add_score(key, f"P{i}", 100 + i * 10, 3, False)
            sc = s.scores(key)
            self.assertEqual(len(sc), storage.MAX_SCORES)
            self.assertEqual(sc[0]["score"], 240)
            self.assertEqual([e["score"] for e in sc], sorted((e["score"] for e in sc), reverse=True))
            self.assertFalse(s.qualifies(key, 100))
            self.assertEqual(s.add_score(key, "Top", 999, 8, True), 0)
            self.assertEqual(s.settings["player"], "Top")
            self.assertEqual(s.add_score(key, "  ", 1000, 1, False), 0)
            self.assertEqual(s.scores(key)[0]["name"], "Tux")
            self.assertEqual(storage.Store().scores(key)[0]["score"], 1000)

    def test_record_stats(self):
        with TempData():
            s = storage.Store()
            g = Game("easy", "expedition", seed=3)
            g.score, g.level, g.tiles_revealed = 500, 4, 77
            s.save_game(g.to_dict())
            flags = s.record(g, False)
            self.assertTrue(flags["best_score"])
            st = s.stats("expedition_easy")
            self.assertEqual((st["played"], st["won"], st["best_level"], st["tiles"]), (1, 0, 4, 77))
            self.assertIsNone(s.current())
            g.score = 100
            self.assertFalse(s.record(g, True)["best_score"])
            self.assertEqual(s.stats("expedition_easy")["won"], 1)

    def test_corrupt_file_is_ignored(self):
        with TempData() as d:
            Path(d, "progress.json").write_text("{not json", encoding="utf-8")
            s = storage.Store()
            self.assertEqual(s.settings["lang"], "hu")
            Path(d, "progress.json").write_text(json.dumps({"settings": {"difficulty": "x"},
                                                            "scores": {"endless_hard": [{"score": "bad"}]}}))
            s = storage.Store()
            self.assertEqual(s.settings["difficulty"], "easy")
            self.assertEqual(s.scores("endless_hard"), [])


if __name__ == "__main__":
    unittest.main()
