"""TuxoMiner rules engine (pure Python, no pygame).

The mine is a grid of ``COLS`` x ``ROWS`` tiles.  The bottom row is the safe
starting gallery; Tux starts there and has to reach the exit on the top row.
Every tile Tux steps on is revealed and shows how many mines touch it (all
eight neighbours), exactly like a minesweeper number.  A revealed ``0`` also
shows its eight neighbours (they are safe anyway) - but there is no chain
reaction: Tux still has to walk the mine to learn more.

Tools:
* flags mark suspected mines (unlimited, removable, a flagged tile cannot be
  walked onto by accident);
* the drop weight smashes a 3x3 area 2-3 tiles away from Tux (mines and rocks
  inside are destroyed, the area is revealed);
* the digbot digs a straight tunnel from Tux in one of four directions and
  reveals it, until it hits a rock, the wall, or a mine (which it destroys,
  losing itself).

Lives: Easy 3, Hard 1.  Stepping on a mine costs a life; the mine explodes
(the crater stays and blocks the tile) and Tux stays on the last safe tile.
Time: Easy only scores time (a quick level earns a bonus); Hard has a
countdown per level and running out of time costs a life too.
Hints: Tux's lantern lights up a safe tile next to the explored area (it is
revealed).  Easy max 3, Hard max 1; every ``HINT_EVERY`` revealed tiles give
one back.

Fairness: the first step is always safe (a quiet pocket above the start
opens automatically), a mine-free walkable path to the exit always exists,
and the generator prefers boards that can be solved by pure logic from the
opening (``Board.fair``).
"""
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field

COLS, ROWS = 16, 12
START_ROW = ROWS - 1
EXPEDITION_LEVELS = 8
HINT_EVERY = 30
MAX_TRIES = 80
DIFFICULTIES = ("easy", "hard")
MODES = ("expedition", "endless")

DIFF = {
    "easy": {"lives": 3, "hints": 3, "countdown": False},
    "hard": {"lives": 1, "hints": 1, "countdown": True},
}

DIRS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}

Cell = tuple  # (x, y)


def level_params(diff: str, level: int) -> dict:
    """Mines, rocks, tools and time for one level (endless keeps growing up to a cap)."""
    level = max(1, int(level))
    if diff == "hard":
        mines = min(50, 26 + 4 * (level - 1))
        weights = min(2, (level + 1) // 3)
        digbots = min(2, level // 4)
    else:
        mines = min(44, 20 + 3 * (level - 1))
        weights = min(3, 1 + (level - 1) // 3)
        digbots = min(3, 1 + level // 4) if level >= 2 else 0
    rocks = 0 if level < 3 else min(12, 2 * (level - 2))
    return {
        "mines": mines,
        "rocks": rocks,
        "weights": weights,
        "digbots": digbots,
        "time_limit": 90 + 8 * level,      # Hard: countdown seconds
        "par_time": 120 + 10 * level,      # Easy: time bonus below this
    }


def neighbours8(x: int, y: int):
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx or dy:
                nx, ny = x + dx, y + dy
                if 0 <= nx < COLS and 0 <= ny < ROWS:
                    yield nx, ny


def neighbours4(x: int, y: int):
    for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
        nx, ny = x + dx, y + dy
        if 0 <= nx < COLS and 0 <= ny < ROWS:
            yield nx, ny


def in_bounds(x: int, y: int) -> bool:
    return 0 <= x < COLS and 0 <= y < ROWS


# ====================================================================== board
@dataclass
class Board:
    mines: set = field(default_factory=set)
    rocks: set = field(default_factory=set)
    start_x: int = 0
    exit_x: int = 0
    fair: bool = True          # solvable by logic from the opening

    @property
    def start(self) -> Cell:
        return (self.start_x, START_ROW)

    @property
    def exit(self) -> Cell:
        return (self.exit_x, 0)

    @property
    def pocket(self) -> Cell:
        """The guaranteed quiet tile above the start: it is a 0 and opens the board."""
        return (self.start_x, START_ROW - 1)

    def count(self, x: int, y: int) -> int:
        return sum(1 for n in neighbours8(x, y) if n in self.mines)


def safe_zone(start_x: int, exit_x: int) -> set:
    zone = {(x, START_ROW) for x in range(COLS)}
    for y in (START_ROW - 1, START_ROW - 2):
        for x in (start_x - 1, start_x, start_x + 1):
            if in_bounds(x, y):
                zone.add((x, y))
    zone.add((exit_x, 0))
    return zone


def path_exists(board: Board) -> bool:
    """A mine- and rock-free 4-connected walk from the start to the exit."""
    blocked = board.mines | board.rocks
    seen = {board.start}
    q = deque([board.start])
    while q:
        c = q.popleft()
        if c == board.exit:
            return True
        for n in neighbours4(*c):
            if n not in seen and n not in blocked:
                seen.add(n)
                q.append(n)
    return False


def flood_reveal(board: Board, start: Cell, revealed: set) -> list:
    """Reveal ``start``; if it is a 0, also reveal its eight (safe) neighbours - one ring only,
    no chain reaction.  Returns the newly revealed cells."""
    new = []
    if start in revealed or start in board.mines or start in board.rocks:
        return new
    revealed.add(start)
    new.append(start)
    if board.count(*start) == 0:
        for n in neighbours8(*start):
            if n not in revealed and n not in board.mines and n not in board.rocks:
                revealed.add(n)
                new.append(n)
    return new


def reachable(board: Board, revealed: set, origin: Cell, blocked: set = frozenset()) -> set:
    """Revealed, walkable tiles Tux can reach from ``origin`` (4-connected)."""
    seen = {origin}
    q = deque([origin])
    while q:
        c = q.popleft()
        for n in neighbours4(*c):
            if n in seen or n not in revealed or n in board.rocks or n in blocked:
                continue
            seen.add(n)
            q.append(n)
    return seen


def initial_revealed(board: Board) -> set:
    revealed = {(x, START_ROW) for x in range(COLS)}
    flood_reveal(board, board.pocket, revealed)
    return revealed


def logic_solvable(board: Board) -> bool:
    """Can a player reach the exit from the opening using only safe deductions?

    Uses the two classic local rules (a number already satisfied by known
    mines -> its other unknown neighbours are safe; a number needing all its
    unknown neighbours -> they are all mines) plus the pairwise subset rule.
    The exit tile is known to be safe, rocks are visible.
    """
    revealed = initial_revealed(board)
    known_mines: set = set()
    origin = board.start
    for _ in range(COLS * ROWS * 2):
        reach = reachable(board, revealed, origin)
        frontier = {n for c in reach for n in neighbours4(*c)
                    if n not in revealed and n not in board.rocks and n not in known_mines}
        if board.exit in frontier or board.exit in reach:
            return True
        safe, mines = _deduce(board, revealed, known_mines)
        known_mines |= mines
        step = [c for c in safe if c in frontier]
        if not step:
            # deduced-safe tiles not yet adjacent still help only once reachable;
            # if nothing at all was learned, logic is stuck
            if not mines:
                return False
            continue
        for c in step:
            flood_reveal(board, c, revealed)
    return False


def _constraints(board: Board, revealed: set, known_mines: set):
    out = []
    for c in revealed:
        unknown = []
        need = board.count(*c)
        for n in neighbours8(*c):
            if n in known_mines:
                need -= 1
            elif n not in revealed and n not in board.rocks:
                unknown.append(n)
        if unknown:
            out.append((frozenset(unknown), need))
    return out


def _deduce(board: Board, revealed: set, known_mines: set):
    safe, mines = set(), set()
    cons = _constraints(board, revealed, known_mines)
    for unk, need in cons:
        if need == 0:
            safe |= unk
        elif need == len(unk):
            mines |= unk
    if safe or mines:
        return safe - mines, mines
    uniq = list({(u, n) for u, n in cons})
    for a, na in uniq:
        for b, nb in uniq:
            if a is b or not a < b:
                continue
            diff = b - a
            if nb - na == 0:
                safe |= diff
            elif nb - na == len(diff):
                mines |= diff
    return safe - mines, mines


def generate(rng: random.Random, diff: str, level: int) -> Board:
    p = level_params(diff, level)
    fallback = None
    for _ in range(MAX_TRIES):
        start_x = rng.randrange(1, COLS - 1)
        exit_x = rng.randrange(COLS)
        zone = safe_zone(start_x, exit_x)
        # keep the exit approachable: the tile below it is never a rock
        free = [(x, y) for y in range(START_ROW) for x in range(COLS) if (x, y) not in zone]
        rng.shuffle(free)
        no_rock = {(exit_x, 1)}
        rocks = set()
        for c in free:
            if len(rocks) >= p["rocks"]:
                break
            if c not in no_rock:
                rocks.add(c)
        rest = [c for c in free if c not in rocks]
        mines = set(rest[: min(p["mines"], len(rest))])
        board = Board(mines, rocks, start_x, exit_x)
        if not path_exists(board):
            continue
        if logic_solvable(board):
            board.fair = True
            return board
        if fallback is None:
            board.fair = False
            fallback = board
    if fallback is None:     # extremely unlikely: carve a straight safe corridor
        board.mines -= {(exit_x, y) for y in range(ROWS)} | {(x, START_ROW - 1) for x in range(COLS)}
        board.rocks -= {(exit_x, y) for y in range(ROWS)} | {(x, START_ROW - 1) for x in range(COLS)}
        board.fair = False
        fallback = board
    return fallback


# ======================================================================= game
@dataclass
class StepResult:
    kind: str                    # moved / blocked / flagged / boom / exit / timeout
    cells: list = field(default_factory=list)   # newly revealed


@dataclass
class DigResult:
    path: list                   # cells the bot passes, in order
    hit: Cell | None             # the mine it destroyed (last cell) or None
    revealed: list = field(default_factory=list)


@dataclass
class WeightResult:
    area: list
    destroyed: list
    smashed_rocks: list
    revealed: list


class Game:
    def __init__(self, difficulty: str = "easy", mode: str = "expedition", seed: int | None = None,
                 start_level: int = 1):
        if difficulty not in DIFFICULTIES:
            difficulty = "easy"
        if mode not in MODES:
            mode = "expedition"
        self.difficulty = difficulty
        self.mode = mode
        self.seed = random.randrange(1 << 30) if seed is None else int(seed)
        self.lives = DIFF[difficulty]["lives"]
        self.max_hints = DIFF[difficulty]["hints"]
        self.hints = self.max_hints
        self.hints_used = 0
        self.hint_progress = 0          # revealed tiles counted towards the next hint
        self.score = 0
        self.total_time = 0.0
        self.tiles_revealed = 0
        self.mines_destroyed = 0
        self.deaths = 0
        self.status = "playing"         # playing / level_won / won / lost
        self.last_bonus: dict = {}
        self.hint_gained = False
        self.level = start_level
        self.start_level()

    # ------------------------------------------------------------ levels
    def start_level(self):
        rng = random.Random(self.seed * 1000 + self.level)
        self.board = generate(rng, self.difficulty, self.level)
        p = level_params(self.difficulty, self.level)
        self.params = p
        self.weights = p["weights"]
        self.digbots = p["digbots"]
        self.flags: set = set()
        self.exploded: set = set()
        self.revealed = initial_revealed(self.board)
        self.tux = self.board.start
        self.level_time = 0.0
        self.level_moves = 0
        self.level_deaths = 0
        self.status = "playing"

    def next_level(self) -> bool:
        """After a won level: go on (returns False when the expedition is complete)."""
        if self.mode == "expedition" and self.level >= EXPEDITION_LEVELS:
            self.status = "won"
            return False
        self.level += 1
        self.start_level()
        return True

    @property
    def countdown(self) -> bool:
        return DIFF[self.difficulty]["countdown"]

    @property
    def time_left(self) -> float:
        return max(0.0, self.params["time_limit"] - self.level_time)

    @property
    def mines_left(self) -> int:
        return len(self.board.mines) - len(self.exploded) - len(self.flags)

    @property
    def is_last_level(self) -> bool:
        return self.mode == "expedition" and self.level >= EXPEDITION_LEVELS

    # ------------------------------------------------------------ helpers
    def count(self, x: int, y: int) -> int:
        return self.board.count(x, y)

    def walkable(self, c: Cell) -> bool:
        return in_bounds(*c) and c not in self.board.rocks and c not in self.exploded

    def reachable(self) -> set:
        return reachable(self.board, self.revealed, self.tux, self.flags | self.exploded)

    def _reveal(self, cell: Cell) -> list:
        new = flood_reveal(self.board, cell, self.revealed)
        new = [c for c in new if c[1] != START_ROW]
        for c in new:
            self.flags.discard(c)
        self._gain(len(new))
        return new

    def _gain(self, n: int):
        if n <= 0:
            return
        self.tiles_revealed += n
        self.score += 2 * n
        self.hint_progress += n
        while self.hint_progress >= HINT_EVERY:
            self.hint_progress -= HINT_EVERY
            if self.hints < self.max_hints:
                self.hints += 1
                self.hint_gained = True

    # ------------------------------------------------------------ actions
    def tick(self, dt: float) -> StepResult | None:
        """Advance the clock; on Hard an expired countdown costs a life."""
        if self.status != "playing":
            return None
        self.level_time += dt
        self.total_time += dt
        if self.countdown and self.level_time >= self.params["time_limit"]:
            self.lives -= 1
            self.deaths += 1
            self.level_deaths += 1
            if self.lives <= 0:
                self.status = "lost"
            else:
                self.level_time = 0.0     # a fresh countdown for the next try
            return StepResult("timeout")
        return None

    def step(self, dx: int, dy: int) -> StepResult:
        if self.status != "playing":
            return StepResult("blocked")
        x, y = self.tux[0] + dx, self.tux[1] + dy
        c = (x, y)
        if abs(dx) + abs(dy) != 1 or not in_bounds(x, y) or c in self.board.rocks or c in self.exploded:
            return StepResult("blocked")
        if c in self.flags:
            return StepResult("flagged")
        self.level_moves += 1
        if c in self.board.mines:
            self.exploded.add(c)
            self.revealed.add(c)
            self.lives -= 1
            self.deaths += 1
            self.level_deaths += 1
            if self.lives <= 0:
                self.status = "lost"
            return StepResult("boom", [c])
        self.tux = c
        new = self._reveal(c)
        if self.board.count(*c) == 0:
            # standing on a 0 always shows its (safe) neighbours - also when it was revealed earlier
            extra = [n for n in neighbours8(*c) if n not in self.revealed and n not in self.board.mines
                     and n not in self.board.rocks and n[1] != START_ROW]
            for n in extra:
                self.revealed.add(n)
                self.flags.discard(n)
            self._gain(len(extra))
            new += extra
        if c == self.board.exit:
            self._finish_level()
            return StepResult("exit", new)
        return StepResult("moved", new)

    def step_dir(self, name: str) -> StepResult:
        dx, dy = DIRS[name]
        return self.step(dx, dy)

    def path_to(self, target: Cell) -> list:
        """Steps (dx, dy) that walk Tux to ``target``: through explored tiles, the last step may
        enter an unexplored tile next to them.  Empty list if impossible."""
        if target == self.tux or not in_bounds(*target):
            return []
        if target in self.board.rocks or target in self.exploded or target in self.flags:
            return []
        blocked = self.flags | self.exploded | self.board.rocks
        prev = {self.tux: None}
        q = deque([self.tux])
        end = None
        while q:
            c = q.popleft()
            if c == target:
                end = c
                break
            if c != self.tux and c not in self.revealed:
                continue          # an unexplored tile can only be the final step
            for n in neighbours4(*c):
                if n in prev or n in blocked:
                    continue
                if n not in self.revealed and n != target:
                    continue
                prev[n] = c
                q.append(n)
        if end is None:
            return []
        steps = []
        c = end
        while prev[c] is not None:
            p = prev[c]
            steps.append((c[0] - p[0], c[1] - p[1]))
            c = p
        steps.reverse()
        return steps

    def toggle_flag(self, c: Cell) -> bool | None:
        """Returns True (flag placed), False (removed) or None (not allowed)."""
        if self.status != "playing" or not in_bounds(*c):
            return None
        if c in self.revealed or c in self.board.rocks or c[1] == START_ROW or c == self.board.exit:
            return None
        if c in self.flags:
            self.flags.discard(c)
            return False
        self.flags.add(c)
        return True

    # drop weight ---------------------------------------------------------
    def weight_ok(self, center: Cell) -> bool:
        if self.status != "playing" or self.weights <= 0 or not in_bounds(*center):
            return False
        d = max(abs(center[0] - self.tux[0]), abs(center[1] - self.tux[1]))
        return 2 <= d <= 3 and center[1] < START_ROW

    def weight_area(self, center: Cell) -> list:
        return [(center[0] + dx, center[1] + dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                if in_bounds(center[0] + dx, center[1] + dy)]

    def default_weight_target(self, direction: str = "up") -> Cell:
        dx, dy = DIRS[direction]
        for dist in (2, 3):
            c = (self.tux[0] + dx * dist, self.tux[1] + dy * dist)
            if self.weight_ok(c):
                return c
        for dist in (2, 3):
            for c in ((self.tux[0] + a, self.tux[1] + b) for a in range(-dist, dist + 1)
                      for b in range(-dist, dist + 1)):
                if self.weight_ok(c):
                    return c
        return (self.tux[0], max(0, self.tux[1] - 2))

    def drop_weight(self, center: Cell) -> WeightResult | None:
        if not self.weight_ok(center):
            return None
        self.weights -= 1
        area = self.weight_area(center)
        destroyed, smashed, revealed = [], [], []
        for c in area:
            if c in self.board.mines:
                self.board.mines.discard(c)
                self.exploded.discard(c)
                destroyed.append(c)
            if c in self.board.rocks:
                self.board.rocks.discard(c)
                smashed.append(c)
            self.flags.discard(c)
        self.mines_destroyed += len(destroyed)
        self.score += 5 * len(destroyed)
        # counts around the area changed: already revealed numbers update automatically
        for c in area:
            if c not in self.revealed:
                revealed += self._reveal(c)
        # a destroyed mine may turn neighbouring revealed tiles into zeros: open them too
        for c in list(self.revealed):
            if self.board.count(*c) == 0:
                for n in neighbours8(*c):
                    if n not in self.revealed and n not in self.board.mines and n not in self.board.rocks:
                        revealed += self._reveal(n)
        return WeightResult(area, destroyed, smashed, revealed)

    # digbot --------------------------------------------------------------
    def dig_path(self, direction: str) -> list:
        dx, dy = DIRS[direction]
        x, y = self.tux
        path = []
        while True:
            x, y = x + dx, y + dy
            c = (x, y)
            if not in_bounds(x, y) or c in self.board.rocks:
                break
            path.append(c)
            if c in self.board.mines:
                break
        return path

    def dig_ok(self, direction: str) -> bool:
        if self.status != "playing" or self.digbots <= 0:
            return False
        path = self.dig_path(direction)
        return bool(path) and any(c not in self.revealed or c in self.board.mines for c in path)

    def use_digbot(self, direction: str) -> DigResult | None:
        if not self.dig_ok(direction):
            return None
        self.digbots -= 1
        path = self.dig_path(direction)
        hit = None
        if path and path[-1] in self.board.mines:
            hit = path[-1]
            self.board.mines.discard(hit)
            self.exploded.discard(hit)
            self.mines_destroyed += 1
            self.score += 5
        revealed = []
        for c in path:
            self.flags.discard(c)
            if c not in self.revealed:
                revealed += self._reveal(c)
        return DigResult(path, hit, revealed)

    # hint ----------------------------------------------------------------
    def hint_target(self) -> Cell | None:
        """The safe unexplored tile next to the reachable area that helps most:
        prefer tiles a player could already deduce, then the one closest to the exit."""
        reach = self.reachable()
        frontier = {n for c in reach for n in neighbours4(*c)
                    if n not in self.revealed and n not in self.board.rocks and n not in self.exploded}
        safe = [c for c in frontier if c not in self.board.mines]
        if not safe:
            return None
        deduced, _m = _deduce(self.board, self.revealed, set(self.exploded) | (self.flags & self.board.mines))
        dist = self._exit_distance()
        return min(safe, key=lambda c: (c not in deduced, dist.get(c, 999), c[1], c[0]))

    def _exit_distance(self) -> dict:
        """Walking distance to the exit over every non-mine, non-rock tile (true layout)."""
        blocked = self.board.mines | self.board.rocks
        dist = {self.board.exit: 0}
        q = deque([self.board.exit])
        while q:
            c = q.popleft()
            for n in neighbours4(*c):
                if n not in dist and n not in blocked:
                    dist[n] = dist[c] + 1
                    q.append(n)
        return dist

    def use_hint(self) -> Cell | None:
        if self.status != "playing" or self.hints <= 0:
            return None
        c = self.hint_target()
        if c is None:
            return None
        self.hints -= 1
        self.hints_used += 1
        self.flags.discard(c)
        self._reveal(c)
        return c

    # level end -----------------------------------------------------------
    def _finish_level(self):
        p = self.params
        bonus = {"level": 50 * self.level}
        if self.countdown:
            bonus["time"] = int(self.time_left) * 3
        else:
            bonus["time"] = max(0, int(p["par_time"] - self.level_time)) * 2
        bonus["tools"] = 15 * (self.weights + self.digbots)
        good = len(self.flags & self.board.mines)
        bonus["flags"] = 5 * good
        if self.level_deaths == 0:
            bonus["perfect"] = 50
        self.last_bonus = bonus
        self.score += sum(bonus.values())
        self.status = "level_won"

    # ------------------------------------------------------------ persistence
    def to_dict(self) -> dict:
        b = self.board
        return {
            "version": 1, "difficulty": self.difficulty, "mode": self.mode, "seed": self.seed,
            "level": self.level, "lives": self.lives, "hints": self.hints, "hints_used": self.hints_used,
            "hint_progress": self.hint_progress, "score": self.score, "total_time": round(self.total_time, 2),
            "tiles_revealed": self.tiles_revealed, "mines_destroyed": self.mines_destroyed, "deaths": self.deaths,
            "status": self.status, "weights": self.weights, "digbots": self.digbots,
            "level_time": round(self.level_time, 2), "level_moves": self.level_moves,
            "level_deaths": self.level_deaths,
            "mines": sorted(b.mines), "rocks": sorted(b.rocks), "start_x": b.start_x, "exit_x": b.exit_x,
            "fair": b.fair, "flags": sorted(self.flags), "exploded": sorted(self.exploded),
            "revealed": sorted(self.revealed), "tux": list(self.tux), "last_bonus": self.last_bonus,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Game":
        g = cls.__new__(cls)
        g.difficulty = d["difficulty"] if d.get("difficulty") in DIFFICULTIES else "easy"
        g.mode = d["mode"] if d.get("mode") in MODES else "expedition"
        g.seed = int(d["seed"])
        g.level = int(d["level"])
        g.lives = int(d["lives"])
        g.max_hints = DIFF[g.difficulty]["hints"]
        g.hints = int(d["hints"])
        g.hints_used = int(d.get("hints_used", 0))
        g.hint_progress = int(d.get("hint_progress", 0))
        g.score = int(d["score"])
        g.total_time = float(d.get("total_time", 0.0))
        g.tiles_revealed = int(d.get("tiles_revealed", 0))
        g.mines_destroyed = int(d.get("mines_destroyed", 0))
        g.deaths = int(d.get("deaths", 0))
        g.status = d.get("status", "playing")
        g.params = level_params(g.difficulty, g.level)
        g.weights = int(d["weights"])
        g.digbots = int(d["digbots"])
        g.level_time = float(d.get("level_time", 0.0))
        g.level_moves = int(d.get("level_moves", 0))
        g.level_deaths = int(d.get("level_deaths", 0))
        tup = lambda seq: {tuple(map(int, c)) for c in seq}  # noqa: E731
        g.board = Board(tup(d["mines"]), tup(d["rocks"]), int(d["start_x"]), int(d["exit_x"]),
                        bool(d.get("fair", True)))
        g.flags = tup(d.get("flags", []))
        g.exploded = tup(d.get("exploded", []))
        g.revealed = tup(d["revealed"])
        g.tux = tuple(map(int, d["tux"]))
        g.last_bonus = dict(d.get("last_bonus") or {})
        g.hint_gained = False
        if not in_bounds(*g.tux) or g.tux in g.board.mines:
            raise ValueError("bad saved position")
        return g
