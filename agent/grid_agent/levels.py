from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from .client import GameClient
from .oracle import shortest_path

WIDTH = HEIGHT = 10
ALLOWED = set("#.CSE")
DEFAULT_DIR = Path(__file__).resolve().parent.parent / "levels"


def _cells(rows) -> dict[tuple[int, int], str]:
    h = len(rows)
    return {(x, h - 1 - i): ch for i, row in enumerate(rows) for x, ch in enumerate(row)}


@dataclass(frozen=True)
class Level:
    id: str
    rows: tuple[str, ...]  # rows[0] is the top row (largest y)
    start: tuple[int, int]
    exit: tuple[int, int]
    optimal_steps: int
    total_coins: int

    def cells(self) -> dict[tuple[int, int], str]:
        return _cells(self.rows)

    def max_steps(self, factor: float) -> int:
        """Step limit: ceil(optimal * factor), never below optimal."""
        return max(self.optimal_steps, math.ceil(round(self.optimal_steps * factor, 6)))


def parse_level(level_id: str, text: str) -> Level:
    rows = [ln.rstrip("\r\n") for ln in text.splitlines() if ln.strip() and not ln.startswith(";")]
    if len(rows) != HEIGHT:
        raise ValueError(f"{level_id}: expected {HEIGHT} rows, got {len(rows)}")

    start = exit_ = None
    coins = 0
    for i, row in enumerate(rows):
        if len(row) != WIDTH:
            raise ValueError(f"{level_id}: row {i} has {len(row)} chars, expected {WIDTH}")
        y = HEIGHT - 1 - i
        for x, ch in enumerate(row):
            if ch not in ALLOWED:
                raise ValueError(f"{level_id}: bad character {ch!r} at ({x},{y})")
            if (x in (0, WIDTH - 1) or y in (0, HEIGHT - 1)) and ch != "#":
                raise ValueError(f"{level_id}: border tile ({x},{y}) must be '#'")
            if ch == "S":
                if start:
                    raise ValueError(f"{level_id}: more than one 'S'")
                start = (x, y)
            elif ch == "E":
                if exit_:
                    raise ValueError(f"{level_id}: more than one 'E'")
                exit_ = (x, y)
            elif ch == "C":
                coins += 1

    if start is None or exit_ is None:
        raise ValueError(f"{level_id}: needs exactly one 'S' and one 'E'")
    path = shortest_path(_cells(rows), start, exit_)
    if path is None:
        raise ValueError(f"{level_id}: exit is not reachable")
    return Level(level_id, tuple(rows), start, exit_, len(path), coins)


def load_levels(folder: str | Path = DEFAULT_DIR) -> list[Level]:
    paths = sorted(Path(folder).glob("*.txt"))
    return [parse_level(p.stem, p.read_text(encoding="utf-8")) for p in paths]


def reset_to_level(client: GameClient, level: Level, *, factor: float,
                   mode: str = "visible_only", vision_radius: int = 2) -> dict:
    return client.reset(mode=mode, level=list(level.rows),
                        max_steps=level.max_steps(factor), vision_radius=vision_radius)
