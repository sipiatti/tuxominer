"""TuxoMiner pygame application: menu, mine board, overlays, records, help, settings."""
from __future__ import annotations

import argparse
import math
import os
import random
import sys

import pygame

from . import __version__, theme
from .audio import Audio
from .engine import (COLS, DIRS, EXPEDITION_LEVELS, HINT_EVERY, ROWS, START_ROW, Game, in_bounds)
from .i18n import set_lang, tr
from .keyinput import disable_text_input, enable_text_input, letter
from .resources import font, icon_path, image
from .storage import Store, key_of
from .ui import (Button, IconButton, Particles, Slider, Snow, card, draw_background, fmt_time, mix,
                 rainbow_title, text, wrap)

W, H = theme.WIDTH, theme.HEIGHT
T = theme.TILE
BX, BY = 264, 76                      # board origin (16 x 12 tiles of 52 px -> 832 x 624)
BOARD = pygame.Rect(BX, BY, COLS * T, ROWS * T)
RIGHT_X, RIGHT_W = 1110, 158
ARROWS = {pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left", pygame.K_RIGHT: "right",
          pygame.K_KP8: "up", pygame.K_KP2: "down", pygame.K_KP4: "left", pygame.K_KP6: "right"}
WALK_STEP = 0.11
BOT_SPEED = 11.0                      # cells / second
WEIGHT_FALL = 0.45


def ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def diff_name(d: str) -> str:
    return tr(d)


def mode_name(m: str) -> str:
    return tr(m)


def cell_rect(c, ox=0, oy=0) -> pygame.Rect:
    return pygame.Rect(BX + c[0] * T + ox, BY + c[1] * T + oy, T, T)


def cell_center(c):
    return (BX + c[0] * T + T / 2, BY + c[1] * T + T / 2)


def cell_at(pos):
    x, y = pos
    if not BOARD.collidepoint(x, y):
        return None
    return ((x - BX) // T, (y - BY) // T)


def direction_to(src, dst):
    """'up'/'down'/'left'/'right' if dst lies in a straight line from src, else None."""
    dx, dy = dst[0] - src[0], dst[1] - src[1]
    if (dx == 0) == (dy == 0):
        return None
    if dx == 0:
        return "down" if dy > 0 else "up"
    return "right" if dx > 0 else "left"


_NUMS: dict = {}


def number_surface(n: int) -> pygame.Surface:
    if n not in _NUMS:
        s = pygame.Surface((T, T), pygame.SRCALPHA)
        text(s, str(n), 34, theme.NUM_COLORS[n], "black", center=(T // 2, T // 2 + 3), outline=theme.WHITE,
             outline_w=2)
        _NUMS[n] = s
    return _NUMS[n]


# ===================================================================== scenes
class Scene:
    music: str | None = "menu"      # background track for this scene (None = keep current)
    typing = False

    def __init__(self, app: "App"):
        self.app = app
        self.buttons: list[Button] = []
        self.t = 0.0

    def handle(self, event):
        for b in self.buttons:
            if b.handle(event):
                return True
        return False

    def update(self, dt):
        self.t += dt
        for b in self.buttons:
            b.update(dt)
        self.refresh_audio_buttons()

    def draw(self, surf):
        for b in self.buttons:
            b.draw(surf)

    def audio_buttons(self, positions, size=52):
        """Round music / effects / settings (/ help) buttons."""
        app = self.app
        out = [IconButton(positions[0], "icons/music.png", theme.BTN_MINT, app.toggle_music, size, tr("tip_music")),
               IconButton(positions[1], "icons/speaker.png", theme.BTN_BLUE, app.toggle_sfx, size, tr("tip_sfx"))]
        if len(positions) > 2:
            out.append(IconButton(positions[2], "icons/gear.png", theme.BTN_PURPLE,
                                  lambda: app.goto(SettingsScene(app, self)), size, tr("tip_settings")))
        if len(positions) > 3:
            out.append(IconButton(positions[3], "icons/question.png", theme.BTN_ORANGE,
                                  lambda: app.goto(HelpScene(app, self)), size, tr("tip_help")))
        self.sound_btns = out
        self.buttons += out
        return out

    def refresh_audio_buttons(self):
        btns = getattr(self, "sound_btns", None)
        if not btns:
            return
        a = self.app.audio
        btns[0].icon = "icons/music_off.png" if a.music_muted else "icons/music.png"
        btns[0].colors = theme.BTN_GREY if a.music_muted else theme.BTN_MINT
        btns[1].icon = "icons/speaker_off.png" if a.sfx_muted else "icons/speaker.png"
        btns[1].colors = theme.BTN_GREY if a.sfx_muted else theme.BTN_BLUE

    def on_language(self):
        """Called after a language switch; scenes rebuild their labels."""


class MenuNav:
    """Keyboard focus for a column/row of buttons: arrows / Tab move, Enter / Space press the focused one."""

    PREV = (pygame.K_UP, pygame.K_LEFT)
    NEXT = (pygame.K_DOWN, pygame.K_RIGHT)

    def __init__(self, buttons, default: int = 0):
        self.buttons = buttons
        self.default = default
        self.focus: int | None = None

    def _show(self):
        for i, b in enumerate(self.buttons):
            b.hover = i == self.focus

    def move(self, d: int):
        n = len(self.buttons)
        start = self.default if self.focus is None else self.focus
        self.focus = start if self.focus is None and d else (start + d) % n
        if Button.on_hover:
            Button.on_hover()
        self._show()

    def draw(self, surf, t: float = 0.0):
        if self.focus is None or self.focus >= len(self.buttons):
            return
        b = self.buttons[self.focus]
        r = b.rect.move(0, -int(b._lift)).inflate(14, 14)
        r.h += 6
        pulse = 0.5 + 0.5 * math.sin(t * 6)
        pygame.draw.rect(surf, mix(theme.TEXT, theme.WHITE, 0.15 * pulse), r, width=4, border_radius=b.radius + 7)

    def handle(self, event) -> bool:
        if event.type == pygame.MOUSEMOTION:
            self.focus = None
            return False
        if event.type != pygame.KEYDOWN:
            return False
        if event.key in self.PREV or (event.key == pygame.K_TAB and event.mod & pygame.KMOD_SHIFT):
            self.move(-1)
            return True
        if event.key in self.NEXT or event.key == pygame.K_TAB:
            self.move(1)
            return True
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            b = self.buttons[self.default if self.focus is None else self.focus]
            if b.action and b.enabled:
                if Button.on_click:
                    Button.on_click()
                b.action()
            return True
        return False


class ConfirmDialog:
    """Modal yes / cancel card drawn on top of a scene. "Cancel" has the keyboard focus by default."""

    def __init__(self, title: str, lines: list[str], on_yes, on_cancel, note: str | None = None):
        self.title, self.lines, self.note = title, lines, note
        self.on_yes, self.on_cancel = on_yes, on_cancel
        self.t = 0.0
        y = 430
        self.yes_btn = Button((W // 2 - 230, y, 210, 58), tr("yes"), theme.BTN_ORANGE, icon="icons/restart.png",
                              action=on_yes)
        self.cancel_btn = Button((W // 2 + 20, y, 210, 58), tr("cancel"), theme.BTN_MINT, action=on_cancel)
        self.buttons = [self.yes_btn, self.cancel_btn]
        self.nav = MenuNav(self.buttons, default=1)
        self.nav.focus = 1
        self.nav._show()

    def handle(self, event) -> bool:
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
            self.on_cancel()
            return True
        if self.nav.handle(event):
            return True
        for b in self.buttons:
            if b.handle(event):
                return True
        return True

    def update(self, dt):
        self.t += dt
        for b in self.buttons:
            b.update(dt)

    def draw(self, surf):
        v = pygame.Surface((W, H), pygame.SRCALPHA)
        v.fill((70, 50, 110, 150))
        surf.blit(v, (0, 0))
        box = pygame.Rect(W // 2 - 340, 170, 680, 360)
        card(surf, box, radius=30)
        rainbow_title(surf, self.title, 50, (W // 2, 218), self.t, wave=3)
        y = 290
        f = font(24, "bold")
        for line in self.lines:
            for part in wrap(line, f, box.w - 80):
                text(surf, part, 24, theme.TEXT, "bold", center=(W // 2, y))
                y += 32
        if self.note:
            text(surf, self.note, 20, theme.TEXT_SOFT, "bold", center=(W // 2, y + 8))
        for b in self.buttons:
            b.draw(surf)
        self.nav.draw(surf, self.t)


# ===================================================================== menu
class MenuScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.confirm: ConfirmDialog | None = None
        self.build()

    def build(self):
        app = self.app
        cur = app.store.current()
        x, w = W // 2 - 200, 400
        y = 236
        self.buttons = []
        if cur:
            self.buttons.append(Button((x, y, w, 52), tr("continue_game", m=mode_name(cur.get("mode", "expedition")),
                                                              d=diff_name(cur.get("difficulty", "easy")).lower(),
                                                              l=cur.get("level", 1)),
                                       theme.BTN_MINT, size=22, action=app.continue_game))
            y += 60
        self.diff_btn = Button((x, y, w, 52), "", theme.BTN_BLUE, icon="icons/level.png", size=24,
                               action=self.flip_diff)
        self.exp_btn = Button((x, y + 60, w, 52), tr("btn_expedition"), theme.BTN_ORANGE, icon="icons/pickaxe.png",
                              size=24, action=lambda: self.ask_new("expedition"))
        self.end_btn = Button((x, y + 120, w, 52), tr("btn_endless"), theme.BTN_PINK, icon="icons/infinity.png",
                              size=24, action=lambda: self.ask_new("endless"))
        self.buttons += [
            self.diff_btn, self.exp_btn, self.end_btn,
            Button((x, y + 180, w, 52), tr("howto"), theme.BTN_PURPLE, icon="icons/question.png", size=24,
                   action=lambda: app.goto(HelpScene(app, self))),
            Button((x, y + 240, w, 52), tr("records"), theme.BTN_YELLOW, icon="icons/trophy.png", size=24,
                   action=lambda: app.goto(RecordsScene(app, self))),
            Button((x, y + 300, w, 52), tr("quit"), theme.BTN_GREY, size=24, action=app.quit),
        ]
        nav_buttons = list(self.buttons)
        self.audio_buttons([(46, H - 46), (108, H - 46), (170, H - 46)], 50)
        self.nav = MenuNav(nav_buttons)
        self._label_diff()

    def _label_diff(self):
        d = self.app.store.settings.get("difficulty", "easy")
        self.diff_btn.label = tr("difficulty", d=diff_name(d))
        self.diff_btn.colors = theme.BTN_BLUE if d == "easy" else theme.BTN_PURPLE

    def flip_diff(self):
        s = self.app.store.settings
        s["difficulty"] = "hard" if s.get("difficulty", "easy") == "easy" else "easy"
        self.app.store.save()
        self._label_diff()

    def ask_new(self, mode: str):
        cur = self.app.store.current()
        if cur:
            self.confirm = ConfirmDialog(tr("confirm_title"), [tr("confirm_text")],
                                         lambda: self.do_new(mode), self.cancel,
                                         note=tr("confirm_now", m=mode_name(cur.get("mode", "expedition")),
                                                 l=cur.get("level", 1), s=cur.get("score", 0)))
        else:
            self.do_new(mode)

    def cancel(self):
        self.confirm = None

    def do_new(self, mode: str):
        self.confirm = None
        self.app.abandon_saved()
        self.app.new_game(mode)

    def on_language(self):
        self.build()

    def update(self, dt):
        super().update(dt)
        if self.confirm:
            self.confirm.update(dt)

    def draw_mini_board(self, surf, cx, cy):
        """A little decorative mine whose numbers really match its two mines."""
        layout = ["hh.fh", "h...h", "...xh", "....h", "....h"]
        mines = {(3, 0), (3, 2)}
        s = 44
        x0, y0 = cx - 5 * s // 2, cy - 5 * s // 2
        card(surf, (x0 - 14, y0 - 14, 5 * s + 28, 5 * s + 28), radius=22)
        for j, row in enumerate(layout):
            for i, ch in enumerate(row):
                r = pygame.Rect(x0 + i * s, y0 + j * s, s, s)
                if ch in "hfx":
                    surf.blit(image("tiles/hidden.png", s), r)
                    if ch == "f":
                        surf.blit(image("tiles/flag.png", s), r)
                    elif ch == "x":
                        surf.blit(image("tiles/mine.png", s), r)
                    continue
                surf.blit(image("tiles/floor.png", s), r)
                n = sum(1 for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (i + dx, j + dy) in mines)
                if n:
                    surf.blit(pygame.transform.smoothscale(number_surface(n), (s, s)), r)
        tux = image("penguins/miner.png", 64)
        bob = math.sin(self.t * 3) * 3
        surf.blit(tux, tux.get_rect(midbottom=(x0 + 2 * s + s // 2, y0 + 5 * s - 2 + bob)))

    def draw(self, surf):
        rainbow_title(surf, "TuxoMiner", 108, (W // 2, 112), self.t)
        text(surf, tr("subtitle"), 25, theme.TEXT_SOFT, "bold", center=(W // 2, 196))
        self.draw_mini_board(surf, 190, 420)
        bob = math.sin(self.t * 2.2) * 8
        img = image("penguins/miner_happy.png", 240)
        surf.blit(img, img.get_rect(midbottom=(W - 190, 600 + bob)))
        super().draw(surf)
        self.nav.draw(surf, self.t)
        info = None
        if self.diff_btn.hover:
            info = tr(f"diff_info_{self.app.store.settings.get('difficulty', 'easy')}")
        elif self.exp_btn.hover:
            info = tr("mode_info_expedition")
        elif self.end_btn.hover:
            info = tr("mode_info_endless")
        if info:
            text(surf, info, 22, theme.TEXT, "bold", center=(W // 2, H - 24))
        text(surf, f"v{__version__}", 18, theme.TEXT_SOFT, "medium", midright=(W - 16, H - 20))
        if self.confirm:
            self.confirm.draw(surf)

    def handle(self, event):
        if self.confirm:
            return self.confirm.handle(event)
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.app.quit()
            return True
        if self.nav.handle(event):
            return True
        return super().handle(event)


# ===================================================================== play
class PlayScene(Scene):
    music = "game"

    def __init__(self, app, game: Game):
        super().__init__(app)
        self.game = game
        self.overlay = None
        self.confirm: ConfirmDialog | None = None
        self.particles = Particles()
        self.tool: str | None = None           # None / flag / weight / digbot
        self.last_dir = "up"
        self.weight_target = None
        self.dig_dir = "up"
        self.hover_cell = None
        self.end_timer: float | None = None
        self.end_kind = ""
        self.build_buttons()
        self.on_new_level(intro=True)

    # ------------------------------------------------------------ setup
    def on_new_level(self, intro=False):
        g = self.game
        self.walk: list = []
        self.walk_t = 0.0
        self.tux_px = list(cell_center(g.tux))
        self.mood = "miner"
        self.mood_t = 0.0
        self.reveal_anim: dict = {}           # cell -> seconds until it pops / age (negative = waiting)
        self.ghosts: dict = {}                # cell -> [kind, seconds]
        self.weight_anim = None
        self.dig_anim = None
        self.hint_cell = None
        self.hint_t = 0.0
        self.shake = 0.0
        self.tool = None
        self.started = g.level_time > 0 or g.level_moves > 0
        self.last_tick_sec = None
        self.msg = None
        if g.status == "playing":
            self.say("msg_level", dur=3.0, n=g.level)
            if g.countdown and not self.started:
                self.say("clock_hint", dur=3.0)
                self.msg = (tr("msg_level", n=g.level) + " " + tr("clock_hint"), theme.TEXT, 3.5)
        if not intro:
            self.save()

    def build_buttons(self):
        x, w = RIGHT_X, RIGHT_W
        mk = lambda y, key, col, icon, act: Button((x, y, w, 60), tr(key), col, icon=icon, size=21,  # noqa: E731
                                                   action=act, radius=16)
        self.flag_btn = mk(84, "tool_flag", theme.BTN_PINK, "tiles/flag.png", lambda: self.set_tool("flag"))
        self.weight_btn = mk(156, "tool_weight", theme.BTN_ORANGE, "tiles/weight.png", lambda: self.set_tool("weight"))
        self.dig_btn = mk(228, "tool_digbot", theme.BTN_BLUE, "tiles/digbot.png", lambda: self.set_tool("digbot"))
        self.hint_btn = mk(300, "tool_hint", theme.BTN_YELLOW, "tiles/lantern.png", self.use_hint)
        self.pause_btn = mk(372, "paused", theme.BTN_PURPLE, "icons/pause.png", self.pause)
        self.pause_btn.label = ""
        self.tool_btns = [(self.flag_btn, "F", None), (self.weight_btn, "D", "weights"),
                          (self.dig_btn, "B", "digbots"), (self.hint_btn, "H", "hints"), (self.pause_btn, "P", None)]
        self.buttons = [b for b, _k, _a in self.tool_btns]
        self.audio_buttons([(x + 24, H - 40), (x + 79, H - 40), (x + 134, H - 40)], 46)

    def on_language(self):
        self.build_buttons()

    # ------------------------------------------------------------ helpers
    def say(self, key, color=theme.TEXT, dur=2.6, **kw):
        self.msg = (tr(key, **kw), color, dur)

    def busy(self) -> bool:
        return self.weight_anim is not None or self.dig_anim is not None or self.end_timer is not None

    def playing(self) -> bool:
        return self.game.status == "playing" and not self.busy()

    def sfx(self, name):
        self.app.audio.play(name)

    def animate_reveal(self, cells, origin=None, delay=0.0, stagger=0.025):
        o = origin or self.game.tux
        for c in cells:
            d = max(abs(c[0] - o[0]), abs(c[1] - o[1]))
            self.reveal_anim[c] = -(delay + d * stagger)

    def after_action(self):
        g = self.game
        if g.hint_gained:
            g.hint_gained = False
            self.sfx("hint_gain")
            self.say("msg_hint_gain", theme.GOOD, 2.6)
            x, y = self.hint_btn.rect.center
            self.particles.sparkle(x, y, 18)
        if g.status == "lost" and self.end_timer is None:
            self.end_timer, self.end_kind = 1.7, "lost"
            self.tool = None
        elif g.status == "level_won" and self.end_timer is None:
            self.end_timer, self.end_kind = 1.1, "level"
            self.tool = None

    def start_clock(self):
        self.started = True

    # ------------------------------------------------------------ actions
    def do_step(self, direction: str) -> str:
        g = self.game
        self.last_dir = direction
        res = g.step_dir(direction)
        if res.kind in ("moved", "exit", "boom"):
            self.start_clock()
        if res.kind == "moved" or res.kind == "exit":
            self.animate_reveal(res.cells)
            self.sfx("reveal" if len(res.cells) > 4 else "step")
            if res.kind == "exit":
                self.mood, self.mood_t = "miner_happy", 99
                self.sfx("level")
                x, y = cell_center(g.tux)
                self.particles.confetti(x, y, 60, 300)
        elif res.kind == "boom":
            c = res.cells[0]
            self.boom_at(c)
            self.say("msg_boom", theme.WARN, 3.0)
            self.walk = []
        elif res.kind == "flagged":
            self.sfx("denied")
            self.say("msg_flagged", theme.WARN)
            self.walk = []
        else:
            self.walk = []
            self.sfx("denied")
        self.after_action()
        return res.kind

    def boom_at(self, c):
        self.sfx("boom")
        self.shake = 0.5
        self.mood, self.mood_t = "miner_dizzy", 1.6
        x, y = cell_center(c)
        self.particles.sparkle(x, y, 22, (255, 150, 60))
        self.particles.sparkle(x, y, 14, (120, 110, 140))

    def walk_to(self, target):
        g = self.game
        steps = g.path_to(target)
        if not steps:
            self.sfx("denied")
            if target not in g.revealed or target != g.tux:
                self.say("msg_no_path", theme.TEXT_SOFT, 2.0)
            return
        self.walk = steps
        self.walk_t = 0.0
        self._walk_next()

    def _walk_next(self):
        if not self.walk:
            return
        dx, dy = self.walk.pop(0)
        name = next(k for k, v in DIRS.items() if v == (dx, dy))
        kind = self.do_step(name)
        if kind != "moved":
            self.walk = []
        self.walk_t = WALK_STEP

    def set_tool(self, tool):
        g = self.game
        if not self.playing():
            return
        self.walk = []
        if self.tool == tool:
            self.tool = None
            return
        if tool == "weight":
            if g.weights <= 0:
                self.sfx("denied")
                self.say("msg_no_weight", theme.WARN)
                return
            self.weight_target = g.default_weight_target(self.last_dir)
        elif tool == "digbot":
            if g.digbots <= 0:
                self.sfx("denied")
                self.say("msg_no_digbot", theme.WARN)
                return
            self.dig_dir = self.last_dir
        self.sfx("click")
        self.tool = tool

    def flag(self, c):
        g = self.game
        r = g.toggle_flag(c)
        if r is None:
            self.sfx("denied")
            if c in g.board.rocks or c in g.revealed:
                pass
            else:
                self.say("msg_flag_bad", theme.TEXT_SOFT, 1.8)
            return False
        self.sfx("flag" if r else "unflag")
        if r:
            x, y = cell_center(c)
            self.particles.sparkle(x, y, 8, theme.BTN_PINK[0])
        return True

    def drop_weight(self, center=None):
        g = self.game
        center = center or self.weight_target
        if center is None or not g.weight_ok(center):
            self.sfx("denied")
            self.say("msg_bad_weight", theme.WARN)
            return False
        ghosts = {c: "rock" for c in g.weight_area(center) if c in g.board.rocks}
        ghosts.update({c: "crater" for c in g.weight_area(center) if c in g.exploded})
        res = g.drop_weight(center)
        self.start_clock()
        for c, kind in ghosts.items():
            self.ghosts[c] = [kind, WEIGHT_FALL]
        self.animate_reveal(res.revealed, center, WEIGHT_FALL + 0.05, 0.035)
        self.weight_anim = {"center": center, "t": 0.0, "res": res}
        self.tool = None
        self.sfx("drop")
        return True

    def use_digbot(self, direction):
        g = self.game
        if not g.dig_ok(direction):
            self.sfx("denied")
            self.say("msg_bad_dig", theme.WARN)
            return False
        start = g.tux
        crater = None
        path = g.dig_path(direction)
        if path and path[-1] in g.exploded:
            crater = path[-1]
        res = g.use_digbot(direction)
        self.start_clock()
        if crater:
            self.ghosts[crater] = ["crater", len(res.path) / BOT_SPEED]
        index = {c: i for i, c in enumerate(res.path)}
        for c in res.revealed:
            i = index.get(c)
            if i is None:
                i = min(range(len(res.path)), key=lambda k: max(abs(res.path[k][0] - c[0]), abs(res.path[k][1] - c[1])))
            self.reveal_anim[c] = -((i + 1) / BOT_SPEED + 0.02)
        self.dig_anim = {"start": start, "path": res.path, "t": 0.0, "hit": res.hit, "res": res, "boomed": False}
        self.tool = None
        self.sfx("bot_go")
        self.sfx("dig")
        return True

    def use_hint(self):
        g = self.game
        if not self.playing():
            return
        self.walk = []
        self.tool = None
        if g.hints <= 0:
            self.sfx("denied")
            self.say("msg_no_hint", theme.WARN)
            return
        before = set(g.revealed)
        c = g.use_hint()
        if c is None:
            self.sfx("denied")
            self.say("msg_hint_none", theme.WARN)
            return
        self.start_clock()
        self.animate_reveal(g.revealed - before, c, 0.0, 0.03)
        self.hint_cell, self.hint_t = c, 2.6
        x, y = cell_center(c)
        self.particles.sparkle(x, y, 20)
        self.sfx("hint")
        self.say("msg_hint", theme.GOOD)
        self.after_action()

    # ------------------------------------------------------------ flow
    def pause(self):
        if self.game.status in ("playing",) and self.overlay is None:
            self.walk = []
            self.overlay = PauseOverlay(self.app, self)
            self.save()

    def ask_new(self):
        g = self.game
        self.confirm = ConfirmDialog(tr("confirm_title"), [tr("confirm_text")], self.do_new, self.cancel_confirm,
                                     note=tr("confirm_now", m=mode_name(g.mode), l=g.level, s=g.score))

    def cancel_confirm(self):
        self.confirm = None

    def do_new(self):
        self.confirm = None
        self.save()
        self.app.abandon_saved()
        self.app.new_game(self.game.mode)

    def save(self):
        if self.game.status in ("playing", "level_won"):
            self.app.store.save_game(self.game.to_dict())

    def leave_to_menu(self):
        self.save()
        self.app.goto(MenuScene(self.app))

    def finish_end(self):
        kind, self.end_timer = self.end_kind, None
        if kind == "lost":
            self.app.audio.duck(3.0)
            self.sfx("defeat")
            self.overlay = ResultOverlay(self.app, self, won=False)
        elif kind == "level":
            self.save()
            self.overlay = LevelOverlay(self.app, self)
        elif kind == "won":
            self.app.audio.duck(4.0)
            self.sfx("victory")
            self.overlay = ResultOverlay(self.app, self, won=True)

    def next_level(self):
        self.overlay = None
        if self.game.next_level():
            self.on_new_level()
        else:
            self.mood = "miner_crown"
            self.end_timer, self.end_kind = 0.01, "won"

    # ------------------------------------------------------------ input
    @property
    def typing(self):
        return bool(self.overlay and getattr(self.overlay, "typing", False))

    def handle(self, event):
        if self.confirm:
            return self.confirm.handle(event)
        if self.overlay:
            return self.overlay.handle(event)
        if event.type == pygame.MOUSEMOTION:
            self.mouse_move(event.pos)
        if super().handle(event):
            return True
        if event.type == pygame.KEYDOWN:
            return self.handle_key(event)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3):
            return self.mouse_down(event.pos, event.button)
        return False

    def handle_key(self, event) -> bool:
        g = self.game
        if event.key == pygame.K_ESCAPE:
            if self.tool:
                self.tool = None
                self.sfx("click")
            else:
                self.pause()
            return True
        ch = letter(event)
        if ch == "p":
            self.pause()
            return True
        if not self.playing():
            return False
        d = ARROWS.get(event.key)
        if ch == "f":
            self.set_tool("flag")
            return True
        if ch == "d":
            if self.tool == "weight":
                self.drop_weight()
            else:
                self.set_tool("weight")
            return True
        if ch == "b":
            if self.tool == "digbot":
                self.use_digbot(self.dig_dir)
            else:
                self.set_tool("digbot")
            return True
        if ch == "h":
            self.use_hint()
            return True
        confirm = event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)
        if self.tool == "flag":
            if d:
                dx, dy = DIRS[d]
                self.flag((g.tux[0] + dx, g.tux[1] + dy))
                self.tool = None
                return True
        elif self.tool == "weight":
            if d:
                dx, dy = DIRS[d]
                x, y = self.weight_target or g.tux
                nx, ny = x + dx, y + dy
                if in_bounds(nx, ny) and max(abs(nx - g.tux[0]), abs(ny - g.tux[1])) <= 3:
                    self.weight_target = (nx, ny)
                    self.sfx("hover")
                return True
            if confirm:
                self.drop_weight()
                return True
        elif self.tool == "digbot":
            if d:
                self.dig_dir = d
                self.use_digbot(d)
                return True
            if confirm:
                self.use_digbot(self.dig_dir)
                return True
        elif d:
            self.walk = []
            self.do_step(d)
            return True
        return False

    def mouse_move(self, pos):
        c = cell_at(pos)
        self.hover_cell = c
        if c is None or not self.playing():
            return
        g = self.game
        if self.tool == "weight" and max(abs(c[0] - g.tux[0]), abs(c[1] - g.tux[1])) <= 3:
            self.weight_target = c
        elif self.tool == "digbot":
            d = direction_to(g.tux, c)
            if d:
                self.dig_dir = d

    def mouse_down(self, pos, button) -> bool:
        c = cell_at(pos)
        if c is None or not self.playing():
            if button == 3 and self.tool:
                self.tool = None
                return True
            return False
        g = self.game
        if button == 3:
            if self.tool in ("weight", "digbot"):
                self.tool = None
                self.sfx("click")
            else:
                self.tool = None
                self.flag(c)
            return True
        if self.tool == "flag":
            self.flag(c)
            self.tool = None
        elif self.tool == "weight":
            self.weight_target = c
            self.drop_weight(c)
        elif self.tool == "digbot":
            d = direction_to(g.tux, c)
            if d:
                self.use_digbot(d)
            else:
                self.sfx("denied")
                self.say("msg_bad_dig", theme.WARN)
        else:
            d = direction_to(g.tux, c)
            if d and abs(c[0] - g.tux[0]) + abs(c[1] - g.tux[1]) == 1:
                self.walk = []
                self.do_step(d)
            elif c != g.tux:
                self.walk_to(c)
        return True

    # ------------------------------------------------------------ update
    def update(self, dt):
        super().update(dt)
        g = self.game
        for b, _k, attr in self.tool_btns:
            if attr:
                b.enabled = getattr(g, attr) > 0 and g.status == "playing"
            elif b is self.flag_btn:
                b.enabled = g.status == "playing"
        if self.confirm:
            self.confirm.update(dt)
        if self.overlay:
            self.overlay.update(dt)
        self.particles.update(dt)
        # Tux glides to his cell
        tx, ty = cell_center(g.tux)
        k = min(1.0, dt * 18)
        self.tux_px[0] += (tx - self.tux_px[0]) * k
        self.tux_px[1] += (ty - self.tux_px[1]) * k
        if self.mood_t > 0:
            self.mood_t -= dt
            if self.mood_t <= 0 and g.status == "playing":
                self.mood = "miner"
        for c in list(self.reveal_anim):
            self.reveal_anim[c] += dt
            if self.reveal_anim[c] > 0.3:
                del self.reveal_anim[c]
        for c in list(self.ghosts):
            self.ghosts[c][1] -= dt
            if self.ghosts[c][1] <= 0:
                del self.ghosts[c]
        self.shake = max(0.0, self.shake - dt)
        self.hint_t = max(0.0, self.hint_t - dt)
        if self.msg:
            m, col, left = self.msg
            self.msg = (m, col, left - dt) if left - dt > 0 else None
        self.update_weight(dt)
        self.update_dig(dt)
        if self.walk:
            self.walk_t -= dt
            if self.walk_t <= 0 and self.playing():
                self._walk_next()
        if self.end_timer is not None and self.overlay is None and self.confirm is None:
            self.end_timer -= dt
            if self.end_timer <= 0:
                self.finish_end()
        # the clock
        if self.overlay is None and self.confirm is None and self.started and g.status == "playing":
            res = g.tick(dt)
            if res is not None and res.kind == "timeout":
                self.boom_at(g.tux)
                self.say("msg_timeout", theme.WARN, 3.0)
                self.walk = []
                self.last_tick_sec = None
                self.after_action()
            elif g.countdown:
                sec = int(g.time_left)
                if sec < 10 and sec != self.last_tick_sec and self.last_tick_sec is not None:
                    self.sfx("tick")
                self.last_tick_sec = sec

    def update_weight(self, dt):
        wa = self.weight_anim
        if not wa:
            return
        before = wa["t"]
        wa["t"] += dt
        if before < WEIGHT_FALL <= wa["t"]:
            res = wa["res"]
            self.sfx("smash")
            self.shake = 0.35
            for c in wa["res"].area:
                x, y = cell_center(c)
                self.particles.sparkle(x, y, 5, (170, 160, 190))
            for c in res.destroyed:
                x, y = cell_center(c)
                self.particles.sparkle(x, y, 16, (255, 170, 70))
            if res.destroyed:
                self.say("msg_smashed", theme.GOOD, 2.6, n=len(res.destroyed))
            else:
                self.say("msg_smashed_none", theme.TEXT, 2.4)
        if wa["t"] >= WEIGHT_FALL + 0.35:
            self.weight_anim = None
            self.after_action()

    def update_dig(self, dt):
        da = self.dig_anim
        if not da:
            return
        da["t"] += dt
        total = len(da["path"]) / BOT_SPEED
        if da["hit"] and not da["boomed"] and da["t"] >= total:
            da["boomed"] = True
            self.sfx("smash")
            self.shake = 0.3
            x, y = cell_center(da["hit"])
            self.particles.sparkle(x, y, 22, (255, 170, 70))
            self.say("msg_bot_hit", theme.GOOD, 2.6)
        if da["t"] >= total + 0.35:
            if not da["hit"]:
                self.say("msg_bot_done", theme.TEXT, 2.0)
            self.dig_anim = None
            self.after_action()

    def dig_pos(self):
        da = self.dig_anim
        path = [da["start"]] + da["path"]
        f = min(len(path) - 1, da["t"] * BOT_SPEED)
        i = int(f)
        a = cell_center(path[i])
        b = cell_center(path[min(i + 1, len(path) - 1)])
        return (a[0] + (b[0] - a[0]) * (f - i), a[1] + (b[1] - a[1]) * (f - i))

    # ------------------------------------------------------------ draw
    def draw(self, surf):
        self.draw_board(surf)
        self.draw_left(surf)
        self.draw_right(surf)
        self.draw_banner(surf)
        self.particles.draw(surf)
        if self.overlay:
            self.overlay.draw(surf)
        if self.confirm:
            self.confirm.draw(surf)

    def draw_board(self, surf):
        g = self.game
        ox = oy = 0
        if self.shake > 0:
            a = 9 * self.shake
            ox, oy = int(random.uniform(-a, a)), int(random.uniform(-a, a))
        frame = BOARD.inflate(16, 16).move(ox, oy)
        pygame.draw.rect(surf, theme.SHADOW, frame.move(0, 6), border_radius=18)
        pygame.draw.rect(surf, (96, 84, 128), frame, border_radius=18)
        show_mines = g.status in ("lost", "level_won", "won")
        exit_c = g.board.exit
        for y in range(ROWS):
            for x in range(COLS):
                c = (x, y)
                r = cell_rect(c, ox, oy)
                anim = self.reveal_anim.get(c)
                ghost = self.ghosts.get(c)
                revealed = c in g.revealed and not (anim is not None and anim < 0)
                if ghost:
                    surf.blit(image("tiles/hidden.png", T), r)
                    surf.blit(image(f"tiles/{ghost[0]}.png", T), r)
                    continue
                if c in g.board.rocks:
                    surf.blit(image("tiles/floor.png", T), r)
                    surf.blit(image("tiles/rock.png", T), r)
                    continue
                if c in g.exploded:
                    surf.blit(image("tiles/crater.png", T), r)
                    continue
                if y == START_ROW:
                    surf.blit(image("tiles/start.png", T), r)
                    n = g.count(x, y)
                    if n:
                        surf.blit(number_surface(n), r)
                    continue
                if not revealed:
                    surf.blit(image("tiles/hidden.png", T), r)
                    if c == exit_c:
                        surf.blit(image("tiles/exit.png", T), r)
                    if show_mines and c in g.board.mines:
                        if c in g.flags:
                            surf.blit(image("tiles/flag.png", T), r)
                        else:
                            surf.blit(image("tiles/mine.png", T), r)
                    elif c in g.flags:
                        surf.blit(image("tiles/flag.png", T), r)
                        if show_mines:
                            pygame.draw.line(surf, theme.WARN, r.move(10, 10).topleft, r.move(-10, -10).bottomright, 5)
                            pygame.draw.line(surf, theme.WARN, (r.right - 10, r.top + 10), (r.left + 10, r.bottom - 10), 5)
                    continue
                img = image("tiles/floor.png", T)
                scale = 1.0
                if anim is not None:
                    scale = 0.6 + 0.4 * ease_out(anim / 0.3)
                if scale < 1.0:
                    surf.blit(image("tiles/hidden.png", T), r)
                    sz = int(T * scale)
                    rr = pygame.Rect(0, 0, sz, sz)
                    rr.center = r.center
                    surf.blit(pygame.transform.smoothscale(img, (sz, sz)), rr)
                else:
                    surf.blit(img, r)
                if c == exit_c:
                    surf.blit(image("tiles/exit.png", T), r)
                    continue
                n = g.count(x, y)
                if n and scale >= 0.85:
                    surf.blit(number_surface(n), r)
        # hint glow
        if self.hint_cell and self.hint_t > 0:
            r = cell_rect(self.hint_cell, ox, oy).inflate(6, 6)
            a = int(120 + 120 * abs(math.sin(self.t * 6)))
            glow = pygame.Surface(r.size, pygame.SRCALPHA)
            pygame.draw.rect(glow, (*theme.HINT_GLOW, min(255, a)), glow.get_rect(), 5, border_radius=10)
            surf.blit(glow, r)
        self.draw_tool_preview(surf, ox, oy)
        # hover outline
        if self.hover_cell and self.overlay is None and not self.tool and self.playing():
            r = cell_rect(self.hover_cell, ox, oy)
            pygame.draw.rect(surf, theme.WHITE, r.inflate(-4, -4), 3, border_radius=8)
        # tux
        img = image(f"penguins/{self.mood}.png", 66)
        bob = math.sin(self.t * 4) * 1.5 if self.mood == "miner" else math.sin(self.t * 9) * 3
        surf.blit(img, img.get_rect(midbottom=(self.tux_px[0] + ox, self.tux_px[1] + T / 2 - 2 + oy + bob)))
        if self.mood == "miner_dizzy":
            for i in range(3):
                a = self.t * 5 + i * 2.1
                sx = self.tux_px[0] + ox + math.cos(a) * 22
                sy = self.tux_px[1] + oy - 34 + math.sin(a) * 6
                surf.blit(image("icons/star.png", 16), (sx - 8, sy - 8))
        # flying weight / digbot
        wa = self.weight_anim
        if wa and wa["t"] < WEIGHT_FALL + 0.1:
            cx, cy = cell_center(wa["center"])
            f = min(1.0, wa["t"] / WEIGHT_FALL) ** 2
            sh = pygame.Surface((3 * T, T), pygame.SRCALPHA)
            pygame.draw.ellipse(sh, (40, 30, 60, int(40 + 90 * f)), sh.get_rect().inflate(-int(60 * (1 - f)), -10))
            surf.blit(sh, sh.get_rect(center=(cx + ox, cy + oy + T * 0.4)))
            wimg = image("tiles/weight.png", int(T * 2.2))
            surf.blit(wimg, wimg.get_rect(center=(cx + ox, cy + oy - (1 - f) * 360)))
        if self.dig_anim:
            x, y = self.dig_pos()
            bimg = image("tiles/digbot.png", 50)
            ang = {"up": 0, "down": 180, "left": 90, "right": -90}
            d = direction_to(self.dig_anim["start"], self.dig_anim["path"][0])
            bimg = pygame.transform.rotate(bimg, ang.get(d, 0)) if d in ("left", "right") else bimg
            surf.blit(bimg, bimg.get_rect(center=(x + ox, y + oy + math.sin(self.t * 30) * 2)))

    def draw_tool_preview(self, surf, ox, oy):
        g = self.game
        if not self.tool or not self.playing() or self.overlay:
            return
        pulse = 0.5 + 0.5 * math.sin(self.t * 6)
        if self.tool == "weight" and self.weight_target:
            ok = g.weight_ok(self.weight_target)
            col = theme.GOOD_GLOW if ok else theme.BAD_GLOW
            # allowed drop ring
            for y in range(ROWS):
                for x in range(COLS):
                    if g.weight_ok((x, y)):
                        r = cell_rect((x, y), ox, oy)
                        pygame.draw.circle(surf, theme.WHITE, (r.right - 10, r.top + 10), 6)
                        pygame.draw.circle(surf, theme.SELECT, (r.right - 10, r.top + 10), 4)
            area = g.weight_area(self.weight_target)
            veil = pygame.Surface((T, T), pygame.SRCALPHA)
            veil.fill((*col, int(80 + 50 * pulse)))
            for c in area:
                surf.blit(veil, cell_rect(c, ox, oy))
            rects = [cell_rect(c, ox, oy) for c in area]
            box = rects[0].unionall(rects[1:])
            pygame.draw.rect(surf, col, box, 4, border_radius=10)
            wimg = image("tiles/weight.png", 40)
            wimg.set_alpha(200)
            surf.blit(wimg, wimg.get_rect(center=cell_rect(self.weight_target, ox, oy).center))
            wimg.set_alpha(255)
        elif self.tool == "digbot":
            for d in DIRS:
                path = g.dig_path(d)
                ok = g.dig_ok(d)
                sel = d == self.dig_dir
                col = theme.GOOD_GLOW if ok else theme.BAD_GLOW
                for c in path:
                    r = cell_rect(c, ox, oy)
                    if sel:
                        v = pygame.Surface((T, T), pygame.SRCALPHA)
                        v.fill((*col, int(70 + 50 * pulse)))
                        surf.blit(v, r)
                    else:
                        pygame.draw.circle(surf, col, r.center, 5)
                if path:
                    dx, dy = DIRS[d]
                    tx, ty = cell_center(g.tux)
                    ax, ay = tx + dx * T * 0.62 + ox, ty + dy * T * 0.62 + oy
                    pygame.draw.circle(surf, col if sel else theme.WHITE, (int(ax), int(ay)), 9 if sel else 6)
        elif self.tool == "flag":
            for d, (dx, dy) in DIRS.items():
                c = (g.tux[0] + dx, g.tux[1] + dy)
                if in_bounds(*c) and c not in g.revealed and c not in g.board.rocks and c[1] != START_ROW:
                    r = cell_rect(c, ox, oy).inflate(-6, -6)
                    pygame.draw.rect(surf, mix(theme.BTN_PINK[0], theme.WHITE, pulse * 0.5), r, 4, border_radius=8)
            if self.hover_cell:
                pygame.draw.rect(surf, theme.BTN_PINK[1], cell_rect(self.hover_cell, ox, oy).inflate(-4, -4), 3,
                                 border_radius=8)

    def draw_left(self, surf):
        g = self.game
        panel = pygame.Rect(14, 14, 234, H - 28)
        card(surf, panel, radius=24)
        cx = panel.centerx
        rainbow_title(surf, "TuxoMiner", 36, (cx, 44), self.t, wave=2)
        text(surf, f"{mode_name(g.mode)} · {diff_name(g.difficulty)}", 19, theme.TEXT_SOFT, "bold", center=(cx, 80))
        lvl = tr("hud_level_of", n=g.level, m=EXPEDITION_LEVELS) if g.mode == "expedition" else tr("hud_level", n=g.level)
        text(surf, lvl, 30, theme.TEXT, "black", center=(cx, 112))
        # lives
        n = max(g.lives, 0)
        total = {"easy": 3, "hard": 1}[g.difficulty]
        s = 34
        x0 = cx - (total * (s + 6) - 6) // 2
        for i in range(total):
            surf.blit(image("icons/heart.png" if i < n else "icons/heart_empty.png", s), (x0 + i * (s + 6), 136))
        y = 190
        pygame.draw.line(surf, theme.CARD_BORDER, (panel.x + 18, y - 8), (panel.right - 18, y - 8), 2)
        text(surf, tr("hud_score"), 20, theme.TEXT_SOFT, "bold", midleft=(panel.x + 22, y + 12))
        text(surf, str(g.score), 30, theme.TEXT, "black", midright=(panel.right - 22, y + 12))
        y += 46
        surf.blit(image("icons/clock.png", 28), (panel.x + 20, y - 2))
        if g.countdown:
            left = g.time_left
            col = theme.WARN if left < 15 and int(self.t * 4) % 2 == 0 else theme.TEXT
            text(surf, tr("hud_left"), 20, theme.TEXT_SOFT, "bold", midleft=(panel.x + 54, y + 12))
            text(surf, fmt_time(math.ceil(left)), 30, col, "black", midright=(panel.right - 22, y + 12))
        else:
            text(surf, tr("hud_time"), 20, theme.TEXT_SOFT, "bold", midleft=(panel.x + 54, y + 12))
            text(surf, fmt_time(g.level_time), 30, theme.TEXT, "black", midright=(panel.right - 22, y + 12))
            par = g.params["par_time"]
            col = theme.GOOD if g.level_time < par else theme.TEXT_SOFT
            text(surf, tr("hud_par", t=fmt_time(par)), 16, col, "bold", midright=(panel.right - 22, y + 38))
        y += 62
        surf.blit(image("tiles/mine.png", 32), (panel.x + 18, y - 4))
        text(surf, tr("hud_mines"), 20, theme.TEXT_SOFT, "bold", midleft=(panel.x + 54, y + 12))
        text(surf, str(g.mines_left), 30, theme.TEXT, "black", midright=(panel.right - 22, y + 12))
        y += 50
        pygame.draw.line(surf, theme.CARD_BORDER, (panel.x + 18, y - 6), (panel.right - 18, y - 6), 2)
        text(surf, tr("tool_hint"), 20, theme.TEXT_SOFT, "bold", midleft=(panel.x + 22, y + 14))
        ls = 34
        for i in range(g.max_hints):
            img = image("tiles/lantern.png" if i < g.hints else "tiles/lantern_gray.png", ls)
            surf.blit(img, (panel.right - 22 - (g.max_hints - i) * (ls + 2), y - 2))
        y += 40
        bar = pygame.Rect(panel.x + 22, y, panel.w - 44, 12)
        pygame.draw.rect(surf, (236, 228, 248), bar, border_radius=6)
        if g.hints < g.max_hints:
            fb = bar.copy()
            fb.w = max(12, int(bar.w * g.hint_progress / HINT_EVERY))
            pygame.draw.rect(surf, theme.HINT_GLOW, fb, border_radius=6)
            text(surf, tr("hint_next", p=g.hint_progress, m=HINT_EVERY), 16, theme.TEXT_SOFT, "bold",
                 center=(cx, y + 28))
        else:
            pygame.draw.rect(surf, theme.HINT_GLOW, bar, border_radius=6)
            text(surf, tr("hint_full"), 16, theme.GOOD, "bold", center=(cx, y + 28))
        # portrait
        img = image(f"penguins/{self.mood}.png", 150)
        bob = math.sin(self.t * 2.4) * 4
        surf.blit(img, img.get_rect(midbottom=(cx, panel.bottom - 14 + bob)))

    def draw_right(self, surf):
        super().draw(surf)
        g = self.game
        for b, key, attr in self.tool_btns:
            r = b.rect.move(0, -int(b._lift))
            if attr:
                cnt = getattr(g, attr)
                pygame.draw.circle(surf, theme.WHITE, (r.right - 6, r.top + 6), 15)
                pygame.draw.circle(surf, b.colors[1] if b.enabled else theme.BTN_GREY[1], (r.right - 6, r.top + 6), 15, 3)
                text(surf, str(cnt), 19, theme.TEXT, "black", center=(r.right - 6, r.top + 7))
            kb = pygame.Rect(0, 0, 24, 22)
            kb.bottomleft = (r.left - 4, r.bottom + 6)
            pygame.draw.rect(surf, theme.WHITE, kb, border_radius=6)
            pygame.draw.rect(surf, theme.CARD_BORDER, kb, 2, border_radius=6)
            text(surf, key, 15, theme.TEXT, "black", center=(kb.centerx, kb.centery + 1))
            active = (self.tool == "flag" and b is self.flag_btn) or (self.tool == "weight" and b is self.weight_btn) \
                or (self.tool == "digbot" and b is self.dig_btn)
            if active:
                pulse = 0.5 + 0.5 * math.sin(self.t * 7)
                pygame.draw.rect(surf, mix(theme.TEXT, theme.WHITE, pulse * 0.4), r.inflate(10, 14).move(0, 3), 4,
                                 border_radius=20)
        # little legend
        y = 462
        for k in ("legend_move", "legend_click", "legend_right", "legend_pause"):
            for line in wrap(tr(k), font(16, "bold"), RIGHT_W):
                text(surf, line, 16, theme.TEXT_SOFT, "bold", center=(RIGHT_X + RIGHT_W // 2, y))
                y += 22
            y += 4

    def draw_banner(self, surf):
        r = pygame.Rect(BX, 12, BOARD.w, 50)
        if self.tool:
            msg, col = tr(f"mode_{self.tool}"), theme.TEXT
            card(surf, r, color=mix(theme.WHITE, theme.HINT_GLOW, 0.25), radius=16, shadow=4)
        elif self.msg:
            msg, col, left = self.msg
            card(surf, r, radius=16, shadow=4, alpha=int(255 * min(1.0, left * 3)))
        else:
            return
        f = font(20, "bold")
        lines = wrap(msg, f, r.w - 30)
        if len(lines) == 1:
            text(surf, msg, 20, col, "bold", center=(r.centerx, r.centery + 2))
        else:
            for i, line in enumerate(lines[:2]):
                text(surf, line, 17, col, "bold", center=(r.centerx, r.y + 15 + i * 20))


# ===================================================================== overlays
class Overlay:
    typing = False

    def __init__(self, app, play: PlayScene):
        self.app = app
        self.play = play
        self.buttons: list[Button] = []
        self.t = 0.0

    def handle(self, event):
        for b in self.buttons:
            if b.handle(event):
                return True
        return True

    def update(self, dt):
        self.t += dt
        for b in self.buttons:
            b.update(dt)

    def veil(self, surf, alpha=150):
        v = pygame.Surface((W, H), pygame.SRCALPHA)
        v.fill((70, 50, 110, alpha))
        surf.blit(v, (0, 0))


class PauseOverlay(Overlay):
    def __init__(self, app, play):
        super().__init__(app, play)
        x = W // 2 - 160
        self.buttons = [
            Button((x, 236, 320, 58), tr("continue"), theme.BTN_MINT, action=self.close),
            Button((x, 304, 320, 58), tr("new_game"), theme.BTN_ORANGE, icon="icons/restart.png", action=self.new),
            Button((x, 372, 320, 58), tr("settings"), theme.BTN_PURPLE, icon="icons/gear.png",
                   action=lambda: app.goto(SettingsScene(app, play))),
            Button((x, 440, 320, 58), tr("howto"), theme.BTN_BLUE, icon="icons/question.png",
                   action=lambda: app.goto(HelpScene(app, play))),
            Button((x, 508, 320, 58), tr("save_menu"), theme.BTN_PINK, icon="icons/home.png", action=self.to_menu),
        ]
        self.nav = MenuNav(self.buttons)

    def close(self):
        self.play.overlay = None

    def new(self):
        self.play.overlay = None
        self.play.ask_new()

    def to_menu(self):
        self.play.overlay = None
        self.play.leave_to_menu()

    def handle(self, event):
        if event.type == pygame.KEYDOWN and (event.key == pygame.K_ESCAPE or letter(event) == "p"):
            self.close()
            return True
        if self.nav.handle(event):
            return True
        return super().handle(event)

    def draw(self, surf):
        self.veil(surf)
        card(surf, (W // 2 - 220, 140, 440, 450), radius=30)
        rainbow_title(surf, tr("paused"), 54, (W // 2, 190), self.t, wave=3)
        for b in self.buttons:
            b.draw(surf)
        self.nav.draw(surf, self.t)


class LevelOverlay(Overlay):
    """Bonus breakdown after reaching the exit."""

    def __init__(self, app, play):
        super().__init__(app, play)
        g = play.game
        self.particles = Particles()
        self.particles.confetti(W // 2, 200, 70)
        label = tr("finish") if g.is_last_level else tr("next_level", n=g.level + 1)
        self.buttons = [
            Button((W // 2 - 300, 556, 280, 62), tr("save_menu"), theme.BTN_PURPLE, icon="icons/home.png", size=24,
                   action=self.menu),
            Button((W // 2 + 20, 556, 280, 62), label, theme.BTN_MINT, icon="icons/pickaxe.png", size=24,
                   action=play.next_level),
        ]
        self.nav = MenuNav(self.buttons, default=1)

    def menu(self):
        self.play.save()
        self.app.goto(MenuScene(self.app))

    def update(self, dt):
        super().update(dt)
        self.particles.update(dt)

    def handle(self, event):
        if self.nav.handle(event):
            return True
        return super().handle(event)

    def draw(self, surf):
        g = self.play.game
        self.veil(surf, 120)
        box = pygame.Rect(W // 2 - 360, 100, 720, 550)
        card(surf, box, radius=32)
        rainbow_title(surf, tr("level_won"), 60, (W // 2, 158), self.t, wave=4)
        lvl = tr("hud_level_of", n=g.level, m=EXPEDITION_LEVELS) if g.mode == "expedition" else tr("hud_level", n=g.level)
        text(surf, lvl, 24, theme.TEXT_SOFT, "bold", center=(W // 2, 214))
        img = image("penguins/miner_happy.png", 150)
        surf.blit(img, img.get_rect(center=(box.x + 110, 390 + math.sin(self.t * 3) * 6)))
        b = g.last_bonus
        rows = [("b_level", b.get("level", 0)), ("b_time", b.get("time", 0)), ("b_tools", b.get("tools", 0)),
                ("b_flags", b.get("flags", 0))]
        if b.get("perfect"):
            rows.append(("b_perfect", b["perfect"]))
        x0, x1 = box.x + 220, box.right - 60
        y = 262
        for i, (k, v) in enumerate(rows):
            shown = min(1.0, max(0.0, self.t * 3 - i * 0.6))
            if shown <= 0:
                continue
            text(surf, tr(k), 24, theme.TEXT, "bold", midleft=(x0, y))
            text(surf, f"+{int(v * shown)}", 26, theme.GOOD, "black", midright=(x1, y))
            y += 40
        pygame.draw.line(surf, theme.CARD_BORDER, (x0, 476), (x1, 476), 3)
        text(surf, tr("total"), 28, theme.TEXT, "black", midleft=(x0, 506))
        text(surf, str(g.score), 34, theme.TEXT, "black", midright=(x1, 506))
        self.particles.draw(surf)
        for bt in self.buttons:
            bt.draw(surf)
        self.nav.draw(surf, self.t)


class ResultOverlay(Overlay):
    """Expedition complete (won) or out of lives (lost); records the game and asks for a name on a new record."""

    def __init__(self, app, play, won: bool):
        super().__init__(app, play)
        self.won = won
        g = play.game
        store = app.store
        self.key = key_of(g.mode, g.difficulty)
        self.flags = store.record(g, won)
        self.entry = store.qualifies(self.key, g.score)
        self.name = store.settings.get("player", "Tux")[:14]
        self.rank: int | None = None
        self.particles = Particles()
        if won:
            for i in range(3):
                self.particles.confetti(W // 2 + (i - 1) * 260, 230, 60)
        self.typing = self.entry
        if self.entry:
            enable_text_input()
        x = W // 2
        self.save_btn = Button((x + 60 + 95, 420, 150, 52), tr("save_score"), theme.BTN_MINT, size=22,
                               action=self.commit)
        self.buttons = [
            Button((x - 300, 566, 280, 62), tr("menu"), theme.BTN_PURPLE, icon="icons/home.png",
                   action=lambda: self.leave(lambda: app.goto(MenuScene(app)))),
            Button((x + 20, 566, 280, 62), tr("play_again"), theme.BTN_PINK, icon="icons/restart.png",
                   action=lambda: self.leave(lambda: app.new_game(g.mode))),
        ]
        if self.entry:
            self.buttons.append(self.save_btn)
        self.nav = MenuNav(self.buttons[:2], default=1)

    def commit(self):
        if self.entry and self.rank is None:
            g = self.play.game
            self.rank = self.app.store.add_score(self.key, self.name, g.score, g.level, self.won)
            self.entry = False
            self.typing = False
            disable_text_input()
            if self.save_btn in self.buttons:
                self.buttons.remove(self.save_btn)
            self.app.audio.play("hint_gain")

    def leave(self, then):
        self.commit()
        then()

    def update(self, dt):
        super().update(dt)
        self.particles.update(dt)
        if self.won and random.random() < dt * 8:
            self.particles.rain(random.uniform(0, W))

    def handle(self, event):
        if self.entry:
            if event.type == pygame.TEXTINPUT:
                for ch in event.text:
                    if ch.isprintable() and len(self.name) < 14:
                        self.name += ch
                return True
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_BACKSPACE:
                    self.name = self.name[:-1]
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.commit()
                elif event.key == pygame.K_ESCAPE:
                    self.commit()
                return True
        elif self.nav.handle(event):
            return True
        return super().handle(event)

    def draw(self, surf):
        g = self.play.game
        self.veil(surf, 130)
        box = pygame.Rect(W // 2 - 400, 80, 800, 580)
        card(surf, box, radius=32)
        if self.won:
            rainbow_title(surf, tr("won_title"), 66, (W // 2, 140), self.t, wave=4)
            sub = tr("won_text")
            img = image("penguins/miner_crown.png", 170)
        else:
            rainbow_title(surf, tr("over_title"), 62, (W // 2, 140), self.t, wave=2)
            sub = tr("over_text", n=g.level)
            img = image("penguins/miner_sad.png", 170)
        text(surf, sub, 24, theme.TEXT, "bold", center=(W // 2, 202))
        surf.blit(img, img.get_rect(center=(box.x + 120, 380 + math.sin(self.t * 3) * 6)))
        cx = W // 2 + 60
        text(surf, tr("res_score", s=g.score), 44, theme.TEXT, "black", center=(cx, 252))
        if self.flags.get("best_score") and g.score > 0:
            text(surf, tr("best_score"), 22, theme.GOOD, "black", center=(cx, 290))
        text(surf, tr("res_stats", t=g.tiles_revealed, m=g.mines_destroyed, h=g.hints_used), 19, theme.TEXT_SOFT,
             "bold", center=(cx, 324))
        text(surf, tr("res_time", t=fmt_time(g.total_time)), 19, theme.TEXT_SOFT, "bold", center=(cx, 348))
        if self.entry:
            text(surf, tr("new_record"), 24, theme.TEXT, "black", center=(cx, 394))
            field = pygame.Rect(cx - 250, 420, 315, 52)
            pygame.draw.rect(surf, theme.WHITE, field, border_radius=14)
            pygame.draw.rect(surf, theme.SELECT, field, 3, border_radius=14)
            caret = "|" if int(self.t * 2) % 2 == 0 else ""
            text(surf, self.name + caret, 28, theme.TEXT, "bold", midleft=(field.x + 16, field.centery + 2))
        elif self.rank is not None:
            text(surf, tr("rank", n=self.rank + 1), 28, theme.GOOD, "black", center=(cx, 430))
            surf.blit(image("icons/trophy.png", 54), (cx - 190, 404))
        self.particles.draw(surf)
        for b in self.buttons:
            b.draw(surf)
        self.nav.draw(surf, self.t)


# ===================================================================== records
class RecordsScene(Scene):
    def __init__(self, app, back=None):
        super().__init__(app)
        self.back = back
        self.buttons = [Button((W // 2 - 130, H - 80, 260, 60), tr("back"), theme.BTN_PINK, action=self.leave)]

    def leave(self):
        self.app.goto(self.back if isinstance(self.back, Scene) else MenuScene(self.app))

    def handle(self, event):
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_BACKSPACE):
            self.leave()
            return True
        return super().handle(event)

    def draw(self, surf):
        rainbow_title(surf, tr("records_title"), 58, (W // 2, 50), self.t, wave=3)
        store = self.app.store
        cols = [("expedition", "easy"), ("expedition", "hard"), ("endless", "easy"), ("endless", "hard")]
        cw, gap = 296, 12
        x0 = (W - (4 * cw + 3 * gap)) // 2
        for i, (m, d) in enumerate(cols):
            key = key_of(m, d)
            x = x0 + i * (cw + gap)
            r = pygame.Rect(x, 96, cw, 520)
            card(surf, r, radius=24)
            col = (theme.BTN_ORANGE if m == "expedition" else theme.BTN_PINK)[1]
            title = mode_name(m)
            tw = font(23, "black").size(title)[0]
            surf.blit(image("icons/pickaxe.png" if m == "expedition" else "icons/infinity.png", 28),
                      (r.centerx - (tw + 36) // 2, 108))
            text(surf, title, 23, col, "black", midleft=(r.centerx - (tw + 36) // 2 + 36, 123))
            dcol = theme.BTN_BLUE[1] if d == "easy" else theme.BTN_PURPLE[1]
            text(surf, diff_name(d), 19, dcol, "black", center=(r.centerx, 150))
            st = store.stats(key)
            for j, line in enumerate(wrap(tr("st_line", p=st["played"], w=st["won"], l=st["best_level"]),
                                          font(14, "bold"), cw - 30)[:2]):
                text(surf, line, 14, theme.TEXT_SOFT, "bold", center=(r.centerx, 176 + j * 17))
            pygame.draw.line(surf, theme.CARD_BORDER, (x + 16, 206), (r.right - 16, 206), 2)
            sc = store.scores(key)
            if not sc:
                for j, line in enumerate(wrap(tr("no_scores"), font(18, "bold"), cw - 40)):
                    text(surf, line, 18, theme.TEXT_SOFT, "bold", center=(r.centerx, 300 + j * 24))
                img = image("penguins/miner.png", 110)
                surf.blit(img, img.get_rect(center=(r.centerx, 440)))
            for j, e in enumerate(sc[:10]):
                y = 228 + j * 38
                medal = theme.TITLE_COLORS[j] if j < 3 else theme.CARD_BORDER
                pygame.draw.circle(surf, medal, (x + 30, y), 14)
                text(surf, str(j + 1), 16, theme.WHITE if j < 3 else theme.TEXT, "black", center=(x + 30, y + 1))
                name = e.get("name", "Tux")
                while font(19, "bold").size(name)[0] > 130 and len(name) > 1:
                    name = name[:-1]
                text(surf, name, 19, theme.TEXT, "bold", midleft=(x + 52, y - 2))
                lv = text(surf, tr("hud_level", n=e.get("level", 1)), 13, theme.TEXT_SOFT, "bold",
                          midleft=(x + 52, y + 14))
                if e.get("won"):
                    surf.blit(image("icons/trophy.png", 14), (lv.right + 4, lv.centery - 8))
                text(surf, str(e["score"]), 22, theme.TEXT, "black", midright=(r.right - 18, y))
        super().draw(surf)


class HelpScene(Scene):
    music = None
    LEFT = [("h_goal", "h_goal_t"), ("h_lives", "h_lives_t"), ("h_tools", "h_tools_t")]
    RIGHT = [("h_hint", "h_hint_t"), ("h_keys", "h_keys_t")]

    def __init__(self, app, back: Scene | None = None):
        super().__init__(app)
        self.back = back
        self.buttons = [Button((W // 2 - 120, H - 66, 240, 54), tr("ok"), theme.BTN_MINT, action=self.leave)]

    def leave(self):
        self.app.goto(self.back or MenuScene(self.app))

    def handle(self, event):
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
            self.leave()
            return True
        return super().handle(event)

    def _column(self, surf, items, x, w, y, start_color=0):
        f = font(18, "medium")
        colors = theme.TITLE_COLORS
        for i, (head, body) in enumerate(items):
            col = colors[(i + start_color) % len(colors)]
            pygame.draw.circle(surf, col, (x + 10, y + 12), 10)
            text(surf, tr(head), 22, col, "black", midleft=(x + 30, y + 12))
            lines = wrap(tr(body), f, w - 30)
            for j, line in enumerate(lines[:8]):
                text(surf, line, 18, theme.TEXT, "medium", midleft=(x + 30, y + 35 + j * 20))
            y += 46 + 20 * min(8, len(lines))
        return y

    def draw(self, surf):
        rainbow_title(surf, tr("help_title"), 56, (W // 2, 44), self.t, wave=3)
        card(surf, (30, 82, W - 60, 566), radius=28)
        self._column(surf, self.LEFT, 54, 600, 98)
        y = self._column(surf, self.RIGHT, 690, 520, 98, 3)
        # tile legend
        items = [("tiles/flag.png", "tool_flag"), ("tiles/weight.png", "tool_weight"),
                 ("tiles/digbot.png", "tool_digbot"), ("tiles/lantern.png", "tool_hint")]
        for i, (img, k) in enumerate(items):
            x = 720 + i * 120
            surf.blit(image(img, 58), (x, y + 6))
            text(surf, tr(k), 17, theme.TEXT, "bold", center=(x + 29, y + 78))
        tux = image("penguins/miner_happy.png", 120)
        surf.blit(tux, tux.get_rect(bottomright=(W - 46, 632)))
        text(surf, tr("h_credit"), 15, theme.TEXT_SOFT, "bold", center=(W // 2, 632))
        super().draw(surf)


class SettingsScene(Scene):
    """Music / effects volume + mute, language, fullscreen."""
    music = None

    def __init__(self, app, back: Scene | None = None):
        super().__init__(app)
        self.back = back
        self.build()

    def build(self):
        app = self.app
        a = app.audio
        x0 = 460
        self.music_slider = Slider((x0, 190, 400, 18), a.music_volume, theme.BTN_MINT, self._music_vol)
        self.sfx_slider = Slider((x0, 278, 400, 18), a.sfx_volume, theme.BTN_BLUE, self._sfx_vol)
        self.sliders = [self.music_slider, self.sfx_slider]
        self.music_btn = IconButton((930, 199), "icons/music.png", theme.BTN_MINT, app.toggle_music, 54, "M")
        self.sfx_btn = IconButton((930, 287), "icons/speaker.png", theme.BTN_BLUE, app.toggle_sfx, 54, "S")
        bx, bw = W // 2 - 270, 540
        self.lang_btn = Button((bx, 350, bw, 54), "", theme.BTN_ORANGE, icon="icons/globe.png", size=24,
                               action=self._lang)
        self.fs_btn = Button((bx, 420, bw, 54), "", theme.BTN_PURPLE, size=24, action=app.toggle_fullscreen)
        self.buttons = [self.music_btn, self.sfx_btn, self.lang_btn, self.fs_btn,
                        Button((W // 2 - 110, H - 96, 220, 54), tr("done"), theme.BTN_PINK, action=self.leave)]
        self.sound_btns = []

    def _music_vol(self, v):
        self.app.audio.set_music_volume(v)
        self.app.store.save()

    def _sfx_vol(self, v):
        self.app.audio.set_sfx_volume(v)
        self.app.audio.play("reveal")
        self.app.store.save()

    def _lang(self):
        s = self.app.store.settings
        s["lang"] = "en" if s.get("lang", "hu") == "hu" else "hu"
        set_lang(s["lang"])
        self.app.store.save()
        self.build()
        if self.back:
            self.back.on_language()
            if isinstance(self.back, PlayScene) and isinstance(self.back.overlay, PauseOverlay):
                self.back.overlay = PauseOverlay(self.app, self.back)

    def leave(self):
        self.app.store.save()
        self.app.goto(self.back or MenuScene(self.app))

    def handle(self, event):
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
            self.leave()
            return True
        for sl in self.sliders:
            if sl.handle(event):
                return True
        return super().handle(event)

    def update(self, dt):
        super().update(dt)
        a, st = self.app.audio, self.app.store.settings
        self.music_slider.value = a.music_volume
        self.sfx_slider.value = a.sfx_volume
        self.music_btn.icon = "icons/music_off.png" if a.music_muted else "icons/music.png"
        self.music_btn.colors = theme.BTN_GREY if a.music_muted else theme.BTN_MINT
        self.sfx_btn.icon = "icons/speaker_off.png" if a.sfx_muted else "icons/speaker.png"
        self.sfx_btn.colors = theme.BTN_GREY if a.sfx_muted else theme.BTN_BLUE
        self.lang_btn.label = tr("language")
        self.fs_btn.label = tr("fullscreen", v=tr("on") if st.get("fullscreen") else tr("off"))
        self.fs_btn.colors = theme.BTN_PURPLE if st.get("fullscreen") else theme.BTN_GREY

    def draw(self, surf):
        rainbow_title(surf, tr("settings"), 60, (W // 2, 56), self.t, wave=3)
        card(surf, (200, 112, W - 400, 500), radius=30)
        a = self.app.audio
        for label, sl, muted, y in ((tr("music"), self.music_slider, a.music_muted, 199),
                                    (tr("sfx"), self.sfx_slider, a.sfx_muted, 287)):
            text(surf, label, 30, theme.TEXT, "black", midleft=(250, y))
            sl.draw(surf, dim=muted)
            pct = tr("muted") if muted else f"{int(round(sl.value * 100))} %"
            text(surf, pct, 19, theme.TEXT_SOFT, "medium", center=(sl.rect.centerx, y + 28))
        if not a.available:
            text(surf, tr("no_audio"), 20, theme.WRONG, "bold", center=(W // 2, 146))
        super().draw(surf)
        text(surf, tr("keys_settings"), 18, theme.TEXT_SOFT, "medium", center=(W // 2, H - 18))


# ======================================================================= app
class App:
    def __init__(self, headless: bool = False, fullscreen: bool | None = None, audio: bool = True):
        if headless:
            os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
            os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        self.headless = headless or os.environ.get("SDL_VIDEODRIVER") == "dummy"
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_caption("TuxoMiner")
        try:
            pygame.display.set_icon(pygame.image.load(str(icon_path())))
        except pygame.error:
            pass
        self.store = Store()
        set_lang(self.store.settings.get("lang", "hu"))
        self.audio = Audio(self.store.settings, enable=audio)
        Button.on_hover = lambda: self.audio.play("hover", 0.6)
        Button.on_click = lambda: self.audio.play("click")
        fs = self.store.settings.get("fullscreen", False) if fullscreen is None else fullscreen
        self.screen = self._set_mode(fs)
        self.clock = pygame.time.Clock()
        self.snow = Snow(16)
        self.scene: Scene = MenuScene(self)
        self.audio.play_music(self.scene.music)
        self.running = True

    def _set_mode(self, fullscreen: bool):
        flags = pygame.SCALED | (pygame.FULLSCREEN if fullscreen else pygame.RESIZABLE)
        if self.headless:
            flags = 0                # the dummy driver has no renderer for SCALED
        try:
            screen = pygame.display.set_mode((W, H), flags)
        except pygame.error:
            screen = pygame.display.set_mode((W, H))
        # IBus & co. would otherwise swallow letter keys (key == 0) – see keyinput.py
        disable_text_input()
        return screen

    # ------------------------------------------------------------ flow
    def goto(self, scene: Scene):
        if not getattr(scene, "typing", False):
            disable_text_input()
        self.scene = scene
        if scene.music:
            self.audio.play_music(scene.music)

    def new_game(self, mode: str = "expedition", seed: int | None = None, difficulty: str | None = None):
        diff = difficulty or self.store.settings.get("difficulty", "easy")
        if diff not in ("easy", "hard"):
            diff = "easy"
        game = Game(diff, mode, seed)
        self.store.save_game(game.to_dict())
        self.goto(PlayScene(self, game))

    def continue_game(self):
        cur = self.store.current()
        if not cur:
            return
        try:
            game = Game.from_dict(cur)
        except (KeyError, TypeError, ValueError):
            self.store.save_game(None)
            self.goto(MenuScene(self))
            return
        if game.status not in ("playing", "level_won"):
            self.store.save_game(None)
            self.goto(MenuScene(self))
            return
        play = PlayScene(self, game)
        self.goto(play)
        if game.status == "level_won":
            play.end_timer, play.end_kind = 0.01, "level"

    def abandon_saved(self):
        """A saved game is given up: counted in the statistics, and a good score still enters the records."""
        cur = self.store.current()
        if not cur:
            return
        try:
            game = Game.from_dict(cur)
        except (KeyError, TypeError, ValueError):
            self.store.save_game(None)
            return
        if game.level_moves > 0 or game.level > 1 or game.score > 0:
            self.store.record(game, False)
            self.store.add_score(key_of(game.mode, game.difficulty), self.store.settings.get("player", "Tux"),
                                 game.score, game.level, False)
        else:
            self.store.save_game(None)

    def toggle_music(self):
        self.audio.toggle_music()
        self.store.save()

    def toggle_sfx(self):
        self.audio.toggle_sfx()
        self.store.save()

    def toggle_fullscreen(self):
        s = self.store.settings
        s["fullscreen"] = not s.get("fullscreen", False)
        self.store.save()
        try:
            pygame.display.toggle_fullscreen()
        except pygame.error:
            self.screen = self._set_mode(s["fullscreen"])
        if not getattr(self.scene, "typing", False):
            disable_text_input()

    def quit(self):
        self.running = False

    def save_running_game(self):
        scene = self.scene
        if isinstance(scene, (SettingsScene, HelpScene)) and isinstance(scene.back, PlayScene):
            scene = scene.back
        if isinstance(scene, PlayScene):
            scene.save()

    # ------------------------------------------------------------ loop
    def step(self, dt: float, events=()):
        for event in events:
            if event.type == pygame.QUIT:
                self.running = False
                continue
            if event.type == pygame.KEYDOWN and not self.scene.typing:
                if event.key == pygame.K_F11:
                    self.toggle_fullscreen()
                    continue
                ch = letter(event)
                if ch == "m":
                    self.toggle_music()
                    continue
                if ch == "s" and not event.mod & pygame.KMOD_CTRL:
                    self.toggle_sfx()
                    continue
            self.scene.handle(event)
        self.audio.update(dt)
        self.snow.update(dt)
        self.scene.update(dt)
        draw_background(self.screen, self.snow)
        self.scene.draw(self.screen)

    def run(self):
        while self.running:
            dt = min(self.clock.tick(theme.FPS) / 1000.0, 0.1)
            self.step(dt, pygame.event.get())
            pygame.display.flip()
        self.save_running_game()
        self.store.save()
        self.audio.shutdown()
        pygame.quit()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tuxominer", description="TuxoMiner – pingvines aknamező-kaland / "
                                                                   "a penguin minefield adventure")
    parser.add_argument("--fullscreen", action="store_true", help="teljes képernyő / fullscreen")
    parser.add_argument("--mute", action="store_true", help="hang nélkül (nem nyitja meg a hangeszközt) / no audio")
    parser.add_argument("--lang", choices=("hu", "en"), help="nyelv / language")
    parser.add_argument("--version", action="version", version=f"TuxoMiner {__version__}")
    args = parser.parse_args(argv)
    app = App(fullscreen=True if args.fullscreen else None, audio=not args.mute)
    if args.lang:
        app.store.settings["lang"] = args.lang
        set_lang(args.lang)
        app.scene = MenuScene(app)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
