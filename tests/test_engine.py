import random
import unittest

from tuxominer import engine as E
from tuxominer.engine import COLS, START_ROW, Game


def fixed_game(mines=(), rocks=(), start_x=5, exit_x=5, diff="easy", mode="expedition"):
    g = Game(diff, mode, seed=1)
    g.board = E.Board(set(mines), set(rocks), start_x, exit_x, True)
    g.revealed = E.initial_revealed(g.board)
    g.tux = g.board.start
    g.flags, g.exploded = set(), set()
    return g


class LevelParams(unittest.TestCase):
    def test_growth_and_caps(self):
        for d in E.DIFFICULTIES:
            prev = None
            for lvl in range(1, 30):
                p = E.level_params(d, lvl)
                self.assertLessEqual(p["mines"], 50)
                self.assertLessEqual(p["rocks"], 12)
                if prev:
                    self.assertGreaterEqual(p["mines"], prev["mines"])
                prev = p
        self.assertGreater(E.level_params("hard", 1)["mines"], E.level_params("easy", 1)["mines"])

    def test_difficulty_rules(self):
        self.assertEqual(Game("easy", seed=1).lives, 3)
        self.assertEqual(Game("hard", seed=1).lives, 1)
        self.assertEqual(Game("easy", seed=1).max_hints, 3)
        self.assertEqual(Game("hard", seed=1).max_hints, 1)
        self.assertFalse(Game("easy", seed=1).countdown)
        self.assertTrue(Game("hard", seed=1).countdown)

    def test_bad_arguments_fall_back(self):
        g = Game("nightmare", "forever", seed=3)
        self.assertEqual((g.difficulty, g.mode), ("easy", "expedition"))


class Generator(unittest.TestCase):
    def test_deterministic(self):
        a = E.generate(random.Random(42), "easy", 3)
        b = E.generate(random.Random(42), "easy", 3)
        self.assertEqual((a.mines, a.rocks, a.start_x, a.exit_x), (b.mines, b.rocks, b.start_x, b.exit_x))
        self.assertEqual(Game("hard", seed=9).board.mines, Game("hard", seed=9).board.mines)

    def test_safe_start_and_path(self):
        for d in E.DIFFICULTIES:
            for lvl in (1, 4, 8, 12):
                for s in range(6):
                    b = E.generate(random.Random(s * 97 + lvl), d, lvl)
                    zone = E.safe_zone(b.start_x, b.exit_x)
                    self.assertFalse(zone & b.mines)
                    self.assertFalse(zone & b.rocks)
                    self.assertEqual(b.count(*b.pocket), 0, "first step up is always safe and quiet")
                    self.assertTrue(E.path_exists(b))
                    self.assertEqual(len(b.mines), E.level_params(d, lvl)["mines"])

    def test_mostly_logic_solvable(self):
        fair = total = 0
        for d in E.DIFFICULTIES:
            for lvl in range(1, 9):
                for s in range(4):
                    fair += E.generate(random.Random(s * 13 + lvl), d, lvl).fair
                    total += 1
        self.assertGreaterEqual(fair / total, 0.9)


class Reveal(unittest.TestCase):
    def test_zero_ring_no_chain(self):
        b = E.Board({(0, 0)}, set(), 8, 8)
        rev = set()
        new = E.flood_reveal(b, (8, 5), rev)
        self.assertEqual(len(new), 9)      # the cell and its ring, no cascade
        self.assertNotIn((8, 3), rev)

    def test_number_reveals_only_itself(self):
        b = E.Board({(5, 4)}, set(), 8, 8)
        rev = set()
        self.assertEqual(E.flood_reveal(b, (5, 5), rev), [(5, 5)])

    def test_initial_opening(self):
        g = Game("easy", seed=5)
        for x in range(COLS):
            self.assertIn((x, START_ROW), g.revealed)
        self.assertIn(g.board.pocket, g.revealed)


class Moves(unittest.TestCase):
    def test_step_reveals_and_scores(self):
        g = fixed_game(mines={(0, 0)})
        r = g.step_dir("up")
        self.assertEqual(r.kind, "moved")
        self.assertEqual(g.tux, (5, START_ROW - 1))
        g.step_dir("up")
        g.step_dir("up")
        self.assertGreater(g.score, 0)
        self.assertEqual(g.score, 2 * g.tiles_revealed)

    def test_boom_costs_life_and_blocks(self):
        g = fixed_game(mines={(5, 8)})
        g.step_dir("up")
        g.step_dir("up")              # (5, 9)
        r = g.step_dir("up")
        self.assertEqual(r.kind, "boom")
        self.assertEqual(g.lives, 2)
        self.assertEqual(g.tux, (5, 9), "Tux stays on the last safe tile")
        self.assertIn((5, 8), g.exploded)
        self.assertEqual(g.step_dir("up").kind, "blocked")
        self.assertEqual(g.lives, 2)

    def test_last_life_loses(self):
        g = fixed_game(mines={(5, 8)}, diff="hard")
        g.step_dir("up")
        g.step_dir("up")
        g.step_dir("up")
        self.assertEqual(g.status, "lost")
        self.assertEqual(g.step_dir("left").kind, "blocked")

    def test_walls_and_rocks(self):
        g = fixed_game(rocks={(5, 10)})
        self.assertEqual(g.step_dir("up").kind, "blocked")
        self.assertEqual(g.step_dir("down").kind, "blocked")

    def test_flags_toggle_and_block(self):
        g = fixed_game(mines={(5, 9)})
        g.step_dir("up")
        self.assertIsNone(g.toggle_flag((5, START_ROW)), "start row cannot be flagged")
        self.assertIsNone(g.toggle_flag(g.tux), "revealed tiles cannot be flagged")
        self.assertTrue(g.toggle_flag((5, 9)))
        self.assertEqual(g.mines_left, 0)
        self.assertEqual(g.step_dir("up").kind, "flagged")
        self.assertEqual(g.lives, 3)
        self.assertFalse(g.toggle_flag((5, 9)))
        self.assertEqual(g.step_dir("up").kind, "boom")

    def test_exit_finishes_level_with_bonus(self):
        g = fixed_game(mines={(0, 0)}, start_x=5, exit_x=5)
        for _ in range(START_ROW):
            r = g.step_dir("up")
        self.assertEqual(r.kind, "exit")
        self.assertEqual(g.status, "level_won")
        b = g.last_bonus
        self.assertEqual(b["level"], 50)
        self.assertIn("perfect", b)
        self.assertGreater(b["time"], 0)

    def test_path_to(self):
        g = fixed_game(mines={(0, 0)})
        steps = g.path_to((9, START_ROW))
        self.assertEqual(len(steps), 4)
        self.assertEqual(g.path_to((9, 2)), [], "cannot walk through unexplored tiles")
        self.assertEqual(len(g.path_to((5, START_ROW - 2))), 2)


class Tools(unittest.TestCase):
    def test_weight(self):
        g = fixed_game(mines={(5, 7), (6, 6), (0, 0)}, rocks={(4, 6)})
        g.step_dir("up")                    # tux (5, 10)
        self.assertFalse(g.weight_ok((5, 9)), "too close")
        self.assertFalse(g.weight_ok((5, 6)), "too far")
        self.assertFalse(g.weight_ok((5, START_ROW)))
        self.assertTrue(g.weight_ok((5, 7)))
        g.toggle_flag((6, 6))
        w = g.weights
        res = g.drop_weight((5, 7))
        self.assertEqual(sorted(res.destroyed), [(5, 7), (6, 6)])
        self.assertEqual(res.smashed_rocks, [(4, 6)])
        self.assertEqual(g.weights, w - 1)
        self.assertNotIn((6, 6), g.flags)
        for c in g.weight_area((5, 7)):
            self.assertIn(c, g.revealed)
        self.assertEqual(g.mines_destroyed, 2)

    def test_weight_none_left(self):
        g = fixed_game()
        g.weights = 0
        self.assertIsNone(g.drop_weight((5, 8)))

    def test_digbot(self):
        g = fixed_game(mines={(5, 4), (0, 0)})
        g.digbots = 1
        self.assertFalse(g.dig_ok("down"))
        res = g.use_digbot("up")
        self.assertEqual(res.hit, (5, 4))
        self.assertEqual(res.path[-1], (5, 4))
        self.assertNotIn((5, 4), g.board.mines)
        self.assertEqual(g.digbots, 0)
        self.assertIsNone(g.use_digbot("up"))

    def test_digbot_stops_at_rock(self):
        g = fixed_game(mines={(0, 0)}, rocks={(5, 6)})
        g.digbots = 1
        res = g.use_digbot("up")
        self.assertIsNone(res.hit)
        self.assertEqual(res.path[-1], (5, 7))

    def test_hint_safe_and_recharges(self):
        g = Game("easy", seed=11)
        before = g.hints
        c = g.use_hint()
        self.assertIsNotNone(c)
        self.assertNotIn(c, g.board.mines)
        self.assertIn(c, g.revealed)
        self.assertEqual(g.hints, before - 1)
        g.hint_progress = E.HINT_EVERY - 1
        g._gain(1)
        self.assertEqual(g.hints, before)
        self.assertTrue(g.hint_gained)
        g.hints = 0
        self.assertIsNone(g.use_hint())


class Flow(unittest.TestCase):
    def test_expedition_ends_after_8(self):
        g = Game("easy", "expedition", seed=2, start_level=8)
        g.status = "level_won"
        self.assertTrue(g.is_last_level)
        self.assertFalse(g.next_level())
        self.assertEqual(g.status, "won")

    def test_endless_goes_on(self):
        g = Game("easy", "endless", seed=2, start_level=8)
        self.assertTrue(g.next_level())
        self.assertEqual(g.level, 9)
        self.assertEqual(g.status, "playing")

    def test_countdown(self):
        g = Game("hard", seed=4)
        g.lives = 2
        r = g.tick(g.params["time_limit"] + 1)
        self.assertEqual(r.kind, "timeout")
        self.assertEqual(g.lives, 1)
        self.assertEqual(g.level_time, 0.0)
        g.tick(g.params["time_limit"] + 1)
        self.assertEqual(g.status, "lost")

    def test_easy_has_no_countdown(self):
        g = Game("easy", seed=4)
        self.assertIsNone(g.tick(10000))
        self.assertEqual(g.lives, 3)

    def test_round_trip(self):
        g = Game("hard", "endless", seed=77, start_level=3)
        g.step_dir("up")
        g.toggle_flag((0, 0)) if (0, 0) not in g.revealed else None
        g.tick(12.5)
        d = g.to_dict()
        h = Game.from_dict(d)
        self.assertEqual(h.to_dict(), d)
        self.assertEqual(h.board.mines, g.board.mines)

    def test_bad_save_rejected(self):
        d = Game("easy", seed=1).to_dict()
        d["tux"] = [99, 99]
        with self.assertRaises(ValueError):
            Game.from_dict(d)


if __name__ == "__main__":
    unittest.main()
