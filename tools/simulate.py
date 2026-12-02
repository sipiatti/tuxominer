#!/usr/bin/env python3
"""Headless TuxoMiner simulations: a logical auto-player runs many games on the pure engine.

    python3 tools/simulate.py [games] [--diff easy|hard] [--mode expedition|endless]

The bot only uses what a player can see (revealed numbers, flags, rocks, craters, the exit)
and the same deduction rules as the generator; when stuck it uses the lantern, then a tool,
and only then guesses.
"""
from __future__ import annotations

import argparse
import random
import sys
import time
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tuxominer import engine as E  # noqa: E402

ON_GUESS = None          # debugging hook: called with (game, known_mines, safe) before a guess


def walk(g: E.Game, goals: set, avoid: set):
    """Shortest walk over revealed tiles to any goal (a goal may be unrevealed). Returns (dx, dy) steps."""
    blocked = avoid | g.exploded | g.board.rocks
    prev = {g.tux: None}
    q = deque([g.tux])
    while q:
        c = q.popleft()
        if c in goals and c != g.tux:
            steps = []
            while prev[c] is not None:
                p = prev[c]
                steps.append((c[0] - p[0], c[1] - p[1]))
                c = p
            return steps[::-1]
        if c != g.tux and c not in g.revealed:
            continue
        for n in E.neighbours4(*c):
            if n in prev or n in blocked or (n not in g.revealed and n not in goals):
                continue
            prev[n] = c
            q.append(n)
    return None


def follow(g: E.Game, steps, log) -> None:
    for dx, dy in steps:
        r = g.step(dx, dy)
        log["steps"] += 1
        if r.kind == "boom":
            log["booms"] += 1
        if r.kind != "moved":
            return


def play_level(g: E.Game, rng: random.Random, log: dict, max_iter: int = 3000) -> None:
    known: set = set()
    guard = 0
    while g.status == "playing" and guard < max_iter:
        guard += 1
        g.tick(0.6)
        if g.status != "playing":
            break
        known &= g.flags | g.exploded        # tools destroy mines (and remove their flags)
        safe, mines = E._deduce(g.board, g.revealed, set(g.exploded) | known)
        fresh = mines - known
        known |= mines
        for m in mines:
            if m not in g.flags and g.toggle_flag(m):
                log["flags"] += 1
        if fresh and not safe:
            continue                         # think again with the new flags
        steps = walk(g, {g.board.exit}, known)
        if steps is not None and len(steps) <= 1 or (steps and all(
                c in g.revealed for c in _cells(g.tux, steps[:-1]))):
            pass
        else:
            steps = None
        if steps is None:
            goals = {c for c in safe if c not in g.revealed and c not in g.board.rocks}
            steps = walk(g, goals, known) if goals else None
        if steps:
            follow(g, steps, log)
            continue
        if g.hints > 0 and g.use_hint():
            log["hints"] += 1
            continue
        dirs = [d for d in ("up", "left", "right", "down") if g.dig_ok(d)]
        if g.digbots > 0 and dirs:
            g.use_digbot(dirs[0])
            log["digbots"] += 1
            continue
        if g.weights > 0:
            cands = [(x, y) for y in range(E.ROWS) for x in range(E.COLS) if g.weight_ok((x, y))]
            if cands:
                best = max(cands, key=lambda c: (sum(1 for a in g.weight_area(c) if a not in g.revealed), -c[1]))
                g.drop_weight(best)
                log["weights"] += 1
                continue
        reach = g.reachable()
        frontier = {n for c in reach for n in E.neighbours4(*c)
                    if n not in g.revealed and n not in g.board.rocks and n not in g.exploded and n not in known}
        if not frontier:
            log["stuck"] += 1
            g.status = "lost"
            break
        if ON_GUESS:
            ON_GUESS(g, known, safe)
        target = min(frontier, key=lambda c: (c[1], rng.random()))
        g.flags.discard(target)
        log["guesses"] += 1
        steps = walk(g, {target}, known)
        if not steps:
            log["stuck"] += 1
            g.status = "lost"
            break
        follow(g, steps, log)


def _cells(origin, steps):
    x, y = origin
    for dx, dy in steps:
        x, y = x + dx, y + dy
        yield (x, y)


def play_game(diff: str, mode: str, seed: int, max_levels: int = 12) -> dict:
    rng = random.Random(seed)
    g = E.Game(diff, mode, seed)
    log = {k: 0 for k in ("steps", "booms", "hints", "digbots", "weights", "guesses", "flags", "stuck")}
    while True:
        play_level(g, rng, log)
        if g.status != "level_won":
            break
        if not g.next_level():
            break
        if mode == "endless" and g.level > max_levels:
            break
        if g.level % 3 == 0:          # exercise the save format on the way
            g = E.Game.from_dict(g.to_dict())
    log.update(status=g.status, level=g.level, score=g.score, lives=g.lives)
    return log


def summary(diff: str, mode: str, games: int, seed0: int = 1000) -> dict:
    res = [play_game(diff, mode, seed0 + i) for i in range(games)]
    out = {"games": games, "won": sum(r["status"] == "won" for r in res),
           "avg_level": sum(r["level"] for r in res) / games, "max_level": max(r["level"] for r in res),
           "avg_score": sum(r["score"] for r in res) / games}
    for k in ("booms", "hints", "digbots", "weights", "guesses", "stuck"):
        out[k] = sum(r[k] for r in res)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("games", nargs="?", type=int, default=40)
    ap.add_argument("--diff", default="easy", choices=E.DIFFICULTIES)
    ap.add_argument("--mode", default="expedition", choices=E.MODES)
    a = ap.parse_args(argv)
    t0 = time.time()
    s = summary(a.diff, a.mode, a.games)
    print(f"{a.mode}/{a.diff}: " + ", ".join(f"{k} {v:.2f}" if isinstance(v, float) else f"{k} {v}"
                                             for k, v in s.items()) + f" ({time.time() - t0:.1f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
