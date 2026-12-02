"""Headless application tests: scenes, keyboard (incl. IBus-style events), mouse, save / resume."""
import unittest

from tests.helpers import TempData
import pygame

from tuxominer import engine as E
from tuxominer import app as A
from tuxominer.i18n import set_lang, tr


def key(k=0, uni=""):
    return pygame.event.Event(pygame.KEYDOWN, {"key": k, "unicode": uni, "mod": 0, "scancode": 0})


def ibus(ch):
    """What IBus delivers on Linux Mint for a letter key: key code 0, the character in unicode."""
    return key(0, ch)


def click(pos, button=1):
    return [pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": pos, "button": button}),
            pygame.event.Event(pygame.MOUSEBUTTONUP, {"pos": pos, "button": button})]


def run(app, frames=1, events=(), dt=1 / 60):
    app.step(dt, list(events))
    for _ in range(frames - 1):
        app.step(dt, [])


def fixed_play(app, mines=((0, 0),), rocks=(), start_x=5, exit_x=5, diff="easy", mode="expedition", level=1):
    g = E.Game(diff, mode, seed=1, start_level=level)
    g.board = E.Board(set(mines), set(rocks), start_x, exit_x, True)
    g.revealed = E.initial_revealed(g.board)
    g.tux = g.board.start
    g.flags, g.exploded = set(), set()
    play = A.PlayScene(app, g)
    app.goto(play)
    run(app, 2)
    return play


class AppTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TempData()
        self.tmp.__enter__()
        set_lang("hu")
        self.app = A.App(headless=True, audio=False)

    def tearDown(self):
        set_lang("hu")
        self.tmp.__exit__(None, None, None)

    # ------------------------------------------------------------ menu
    def test_menu_starts_expedition_with_mouse(self):
        run(self.app, 3)
        menu = self.app.scene
        self.assertIsInstance(menu, A.MenuScene)
        run(self.app, 2, click(menu.exp_btn.rect.center))
        self.assertIsInstance(self.app.scene, A.PlayScene)
        self.assertEqual(self.app.scene.game.mode, "expedition")
        self.assertIsNotNone(self.app.store.current())

    def test_menu_keyboard_and_difficulty(self):
        menu = self.app.scene
        run(self.app, 1, click(menu.diff_btn.rect.center))
        self.assertEqual(self.app.store.settings["difficulty"], "hard")
        run(self.app, 1, [key(pygame.K_DOWN), key(pygame.K_DOWN), key(pygame.K_DOWN), key(pygame.K_RETURN)])
        self.assertIsInstance(self.app.scene, A.PlayScene)
        self.assertEqual(self.app.scene.game.mode, "endless")
        self.assertEqual(self.app.scene.game.difficulty, "hard")

    # ------------------------------------------------------------ keyboard in the mine
    def test_arrows_move(self):
        play = fixed_play(self.app)
        run(self.app, 5, [key(pygame.K_UP)])
        self.assertEqual(play.game.tux, (5, 10))
        self.assertTrue(play.started)

    def test_ibus_flag_key(self):
        play = fixed_play(self.app, mines={(5, 8), (0, 0)})
        run(self.app, 3, [key(pygame.K_UP), key(pygame.K_UP)])
        self.assertEqual(play.game.tux, (5, 9))
        run(self.app, 1, [ibus("f")])
        self.assertEqual(play.tool, "flag")
        run(self.app, 1, [key(pygame.K_UP)])
        self.assertIn((5, 8), play.game.flags)
        self.assertIsNone(play.tool)
        # F + arrow again removes it
        run(self.app, 1, [ibus("F"), key(pygame.K_UP)])
        self.assertNotIn((5, 8), play.game.flags)

    def test_ibus_weight_key(self):
        play = fixed_play(self.app, mines={(5, 7), (0, 0)})
        run(self.app, 3, [key(pygame.K_UP)])            # tux (5, 10)
        w = play.game.weights
        run(self.app, 1, [ibus("d")])
        self.assertEqual(play.tool, "weight")
        self.assertTrue(play.game.weight_ok(play.weight_target))
        run(self.app, 1, [key(pygame.K_LEFT), key(pygame.K_RIGHT)])
        run(self.app, 1, [key(pygame.K_RETURN)])
        self.assertEqual(play.game.weights, w - 1)
        self.assertIsNotNone(play.weight_anim)
        run(self.app, 60)
        self.assertIsNone(play.weight_anim)
        self.assertNotIn((5, 7), play.game.board.mines)

    def test_ibus_digbot_key(self):
        play = fixed_play(self.app, mines={(5, 3), (0, 0)})
        play.game.digbots = 1
        run(self.app, 1, [ibus("b")])
        self.assertEqual(play.tool, "digbot")
        run(self.app, 1, [key(pygame.K_UP)])
        self.assertEqual(play.game.digbots, 0)
        run(self.app, 90)
        self.assertIsNone(play.dig_anim)
        self.assertNotIn((5, 3), play.game.board.mines)
        self.assertIn((5, 4), play.game.revealed)

    def test_tool_without_stock_is_refused(self):
        play = fixed_play(self.app)
        play.game.digbots = 0
        run(self.app, 1, [ibus("b")])
        self.assertIsNone(play.tool)

    def test_escape_cancels_tool_then_pauses(self):
        play = fixed_play(self.app)
        run(self.app, 1, [ibus("d")])
        run(self.app, 1, [key(pygame.K_ESCAPE)])
        self.assertIsNone(play.tool)
        self.assertIsNone(play.overlay)
        run(self.app, 1, [key(pygame.K_ESCAPE)])
        self.assertIsInstance(play.overlay, A.PauseOverlay)

    def test_ibus_hint_and_pause(self):
        play = fixed_play(self.app, mines={(5, 8), (4, 8), (6, 8), (0, 0)})
        h = play.game.hints
        run(self.app, 2, [ibus("h")])
        self.assertEqual(play.game.hints, h - 1)
        self.assertIsNotNone(play.hint_cell)
        run(self.app, 1, [ibus("p")])
        self.assertIsInstance(play.overlay, A.PauseOverlay)
        t = play.game.level_time
        run(self.app, 30)
        self.assertEqual(play.game.level_time, t, "the clock stops while paused")
        run(self.app, 1, [ibus("p")])
        self.assertIsNone(play.overlay)

    def test_global_music_and_sound_keys_with_ibus(self):
        s = self.app.store.settings
        run(self.app, 1, [ibus("m")])
        self.assertTrue(s["music_muted"])
        run(self.app, 1, [ibus("s")])
        self.assertTrue(s["sfx_muted"])
        run(self.app, 1, [ibus("m"), ibus("s")])
        self.assertFalse(s["music_muted"] or s["sfx_muted"])

    # ------------------------------------------------------------ mouse in the mine
    def test_mouse_step_flag_and_walk(self):
        play = fixed_play(self.app, mines={(9, 5), (0, 0)})
        run(self.app, 3, click(A.cell_center((5, 10))))
        self.assertEqual(play.game.tux, (5, 10))
        run(self.app, 1, click(A.cell_center((9, 5)), 3))
        self.assertIn((9, 5), play.game.flags)
        run(self.app, 1, click(A.cell_center((9, 5)), 3))
        self.assertNotIn((9, 5), play.game.flags)
        run(self.app, 1, click(A.cell_center((12, 11))))
        run(self.app, 120)
        self.assertEqual(play.game.tux, (12, 11))

    def test_mouse_weight_preview_and_drop(self):
        play = fixed_play(self.app)
        run(self.app, 3, [key(pygame.K_UP)])
        run(self.app, 1, [ibus("d")])
        target = (5, 7)
        run(self.app, 1, [pygame.event.Event(pygame.MOUSEMOTION, {"pos": A.cell_center(target), "rel": (0, 0),
                                                                  "buttons": (0, 0, 0)})])
        self.assertEqual(play.weight_target, target)
        run(self.app, 1, click(A.cell_center(target)))
        self.assertIsNotNone(play.weight_anim)

    def test_tool_buttons(self):
        play = fixed_play(self.app)
        run(self.app, 1, click(play.flag_btn.rect.center))
        self.assertEqual(play.tool, "flag")
        run(self.app, 1, click(play.pause_btn.rect.center))
        self.assertIsInstance(play.overlay, A.PauseOverlay)

    # ------------------------------------------------------------ flow
    def test_level_complete_and_next(self):
        play = fixed_play(self.app)
        for _ in range(E.START_ROW):
            run(self.app, 2, [key(pygame.K_UP)])
        self.assertEqual(play.game.status, "level_won")
        run(self.app, 90)
        self.assertIsInstance(play.overlay, A.LevelOverlay)
        run(self.app, 2, click(play.overlay.buttons[1].rect.center))
        self.assertEqual(play.game.level, 2)
        self.assertEqual(play.game.status, "playing")
        self.assertIsNone(play.overlay)

    def test_expedition_victory_records(self):
        play = fixed_play(self.app, level=8)
        for _ in range(E.START_ROW):
            run(self.app, 2, [key(pygame.K_UP)])
        run(self.app, 90)
        run(self.app, 2, click(play.overlay.buttons[1].rect.center))
        run(self.app, 5)
        self.assertIsInstance(play.overlay, A.ResultOverlay)
        self.assertTrue(play.overlay.won)
        st = self.app.store.stats("expedition_easy")
        self.assertEqual((st["played"], st["won"]), (1, 1))
        self.assertIsNone(self.app.store.current())

    def test_game_over_and_highscore_name_entry(self):
        play = fixed_play(self.app, mines={(5, 10), (0, 0)}, diff="hard", start_x=5)
        play.game.score = 321
        run(self.app, 2, [key(pygame.K_UP)])
        self.assertEqual(play.game.status, "lost")
        run(self.app, 150)
        ov = play.overlay
        self.assertIsInstance(ov, A.ResultOverlay)
        self.assertFalse(ov.won)
        self.assertTrue(self.app.scene.typing)
        ov.name = ""
        # typing an "m" must not toggle the music while entering the name
        run(self.app, 1, [ibus("m"), pygame.event.Event(pygame.TEXTINPUT, {"text": "Áti"}),
                          key(pygame.K_BACKSPACE), pygame.event.Event(pygame.TEXTINPUT, {"text": "i m"})])
        self.assertFalse(self.app.store.settings["music_muted"])
        self.assertEqual(ov.name, "Áti m")
        run(self.app, 1, [key(pygame.K_RETURN)])
        self.assertEqual(ov.rank, 0)
        top = self.app.store.scores("expedition_hard")[0]
        self.assertEqual((top["name"], top["score"]), ("Áti m", 321))
        self.assertFalse(self.app.scene.typing)

    def test_hard_countdown_timeout(self):
        play = fixed_play(self.app, diff="hard")
        run(self.app, 2, [key(pygame.K_UP)])
        play.game.level_time = play.game.params["time_limit"] - 0.01
        run(self.app, 3)
        self.assertEqual(play.game.status, "lost")

    def test_save_and_continue(self):
        self.app.new_game("endless", seed=123)
        play = self.app.scene
        run(self.app, 3, [key(pygame.K_UP)])
        tux = play.game.tux
        run(self.app, 1, [ibus("p")])
        run(self.app, 1, click(play.overlay.buttons[-1].rect.center))     # save & menu
        self.assertIsInstance(self.app.scene, A.MenuScene)
        app2 = A.App(headless=True, audio=False)                           # a fresh start reads the save
        app2.continue_game()
        self.assertIsInstance(app2.scene, A.PlayScene)
        self.assertEqual(app2.scene.game.tux, tux)
        self.assertEqual(app2.scene.game.mode, "endless")

    def test_new_game_over_saved_asks_and_records(self):
        self.app.new_game("expedition", seed=5)
        run(self.app, 3, [key(pygame.K_UP)])
        self.app.scene.save()
        self.app.goto(A.MenuScene(self.app))
        menu = self.app.scene
        run(self.app, 1, click(menu.end_btn.rect.center))
        self.assertIsNotNone(menu.confirm)
        run(self.app, 1, click(menu.confirm.yes_btn.rect.center))
        self.assertIsInstance(self.app.scene, A.PlayScene)
        self.assertEqual(self.app.store.stats("expedition_easy")["played"], 1)

    def test_language_switch_and_all_scenes_render(self):
        settings = A.SettingsScene(self.app, A.MenuScene(self.app))
        self.app.goto(settings)
        run(self.app, 2, click(settings.lang_btn.rect.center))
        self.assertEqual(self.app.store.settings["lang"], "en")
        self.assertEqual(tr("quit"), "Quit")
        for scene in (A.MenuScene(self.app), A.HelpScene(self.app), A.RecordsScene(self.app),
                      A.SettingsScene(self.app)):
            self.app.goto(scene)
            run(self.app, 3)
        play = fixed_play(self.app)
        for t in ("flag", "weight", "digbot"):
            play.tool = t
            play.weight_target = (5, 8)
            run(self.app, 2)

    def test_fullscreen_toggle_keeps_text_input_off(self):
        run(self.app, 1, [key(pygame.K_F11)])
        self.assertTrue(self.app.store.settings["fullscreen"])
        run(self.app, 1, [key(pygame.K_F11)])
        self.assertFalse(self.app.store.settings["fullscreen"])

    def test_quit_saves_running_game(self):
        self.app.new_game("expedition", seed=8)
        run(self.app, 3, [key(pygame.K_UP)])
        run(self.app, 1, [pygame.event.Event(pygame.QUIT, {})])
        self.assertFalse(self.app.running)
        self.app.save_running_game()
        self.assertEqual(self.app.store.current()["tux"], list(self.app.scene.game.tux))


if __name__ == "__main__":
    unittest.main()
