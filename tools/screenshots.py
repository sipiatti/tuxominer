#!/usr/bin/env python3
"""Render README / store screenshots headlessly into a folder (default: ../tuxominer_screens)."""
from __future__ import annotations

import os
import random
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
os.environ["TUXOMINER_DATA_DIR"] = tempfile.mkdtemp(prefix="tuxominer-shots-")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import pygame  # noqa: E402

import simulate  # noqa: E402
from tuxominer import app as A  # noqa: E402
from tuxominer import engine as E  # noqa: E402
from tuxominer.i18n import set_lang  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "tuxominer_screens"


def run(app, frames=1, events=()):
    app.step(1 / 60, list(events))
    for _ in range(frames - 1):
        app.step(1 / 60, [])


def shot(app, name):
    OUT.mkdir(parents=True, exist_ok=True)
    pygame.image.save(app.screen, str(OUT / f"{name}.png"))
    print(OUT / f"{name}.png")


def midgame(app, seed=21, level=3, iters=9, diff="easy", mode="expedition"):
    g = E.Game(diff, mode, seed=seed, start_level=level)
    log = {k: 0 for k in ("steps", "booms", "hints", "digbots", "weights", "guesses", "flags", "stuck")}
    simulate.play_level(g, random.Random(seed), log, max_iter=iters)
    g.level_time = 47.3
    g.total_time = 47.3 + 61 * (level - 1)
    g.score += 410
    play = A.PlayScene(app, g)
    app.goto(play)
    play.started = True
    play.msg = None
    run(app, 40)
    play.msg = None
    return play


def main():
    set_lang("hu")
    app = A.App(headless=True, audio=False)
    store = app.store
    for i, (n, s) in enumerate([("Ati", 4120), ("Zsófi", 3650), ("Tux", 2980), ("Bence", 2210), ("Panni", 1490)]):
        store.add_score("expedition_easy", n, s, 8 if i < 2 else 6 - i, i < 2)
    store.add_score("endless_easy", "Ati", 5230, 11, False)
    store.add_score("expedition_hard", "Zsófi", 2875, 8, True)
    store.data["stats"]["expedition_easy"].update(played=9, won=2, best_level=8)
    run(app, 30)
    shot(app, "01_menu")

    play = midgame(app)
    play.hover_cell = None
    run(app, 2)
    shot(app, "02_gameplay")

    # weight preview
    g = play.game
    play.set_tool("weight")
    tgt = g.default_weight_target("up")
    play.weight_target = tgt
    run(app, 12)
    shot(app, "03_tool_weight_preview")
    play.tool = None
    if g.digbots == 0:
        g.digbots = 1
    play.set_tool("digbot")
    play.dig_dir = "up"
    run(app, 12)
    shot(app, "04_tool_digbot_preview")
    play.tool = None

    # level complete
    lv = A.LevelOverlay(app, play)
    g.last_bonus = {"level": 150, "time": 146, "tools": 30, "flags": 35, "perfect": 50}
    play.overlay = lv
    run(app, 80)
    shot(app, "05_level_complete")

    # victory
    play.overlay = None
    g.level, g.status, g.score, g.tiles_revealed, g.mines_destroyed = 8, "won", 4480, 612, 9
    g.total_time = 1011
    store.save_game(None)
    play.mood = "miner_crown"
    play.overlay = A.ResultOverlay(app, play, won=True)
    play.overlay.name = "Ati"
    run(app, 50)
    shot(app, "06_victory")

    # game over (hard)
    play2 = midgame(app, seed=33, level=5, iters=6, diff="hard")
    g2 = play2.game
    hidden = [c for c in g2.board.mines if any(n in g2.revealed for n in E.neighbours8(*c))]
    if hidden:
        g2.exploded.add(hidden[0])
        g2.revealed.add(hidden[0])
    g2.lives, g2.status = 0, "lost"
    play2.mood = "miner_sad"
    run(app, 5)
    play2.overlay = A.ResultOverlay(app, play2, won=False)
    play2.overlay.commit()
    run(app, 40)
    shot(app, "07_game_over")

    # English UI
    store.settings["lang"] = "en"
    set_lang("en")
    play3 = midgame(app, seed=44, level=2, iters=7)
    play3.say("msg_hint_gain", A.theme.GOOD, 5)
    run(app, 2)
    shot(app, "08_gameplay_en")
    app.goto(A.MenuScene(app))
    run(app, 20)
    shot(app, "09_menu_en")
    set_lang("hu")
    store.settings["lang"] = "hu"
    app.goto(A.RecordsScene(app))
    run(app, 10)
    shot(app, "10_records")
    app.goto(A.HelpScene(app))
    run(app, 10)
    shot(app, "11_help")
    app.goto(A.SettingsScene(app))
    run(app, 10)
    shot(app, "12_settings")


if __name__ == "__main__":
    main()
