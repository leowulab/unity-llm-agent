from __future__ import annotations

from collections import deque

DIRS = {"up": (0, 1), "down": (0, -1), "left": (-1, 0), "right": (1, 0)}


def parse_map(rows: list[str]) -> dict[tuple[int, int], str]:
    """Parse observation['map'] into {(x, y): char}. The first row is the x-axis header and is skipped."""
    cells: dict[tuple[int, int], str] = {}
    for row in rows[1:]:
        label, body = row.split("|", 1)
        y = int(label.strip())
        for x, ch in enumerate(body.split()):
            cells[(x, y)] = ch
    return cells


def shortest_path(cells, start, goal) -> list[str] | None:"""BFS. '#' and '?' are impassable. Returns a list of directions, or None if unreachable.""""""BFS。'#' 與 '?' 視為不可通行。回傳方向序列,不可達回傳 None。"""
    prev = {start: None}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        if cur == goal:
            break
        for name, (dx, dy) in DIRS.items():
            nxt = (cur[0] + dx, cur[1] + dy)
            if nxt in prev or cells.get(nxt, "#") in ("#", "?"):
                continue
            prev[nxt] = (cur, name)
            queue.append(nxt)

    if goal not in prev:
        return None
    path = []
    node = goal
    while prev[node] is not None:
        parent, name = prev[node]
        path.append(name)
        node = parent
    return path[::-1]

def distances(cells, source) -> dict[tuple[int, int], int]:
    """BFS step-count table from source. '#' and '?' are impassable."""
    dist = {source: 0}
    queue = deque([source])
    while queue:
        cur = queue.popleft()
        for dx, dy in DIRS.values():
            nxt = (cur[0] + dx, cur[1] + dy)
            if nxt in dist or cells.get(nxt, "#") in ("#", "?"):
                continue
            dist[nxt] = dist[cur] + 1
            queue.append(nxt)
    return dist