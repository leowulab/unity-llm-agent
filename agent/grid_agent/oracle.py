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


def shortest_path(cells, start, goal) -> list[str] | None:
    """BFS. '#' and '?' are impassable. Returns a list of directions, or None if unreachable.""""""BFS。'#' 與 '?' 視為不可通行。回傳方向序列,不可達回傳 None。"""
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

def best_coins(cells, start, goal, budget) -> int:
    """Max coins collectable within the step budget while still reaching the exit (subset DP, at most 16 coins)."""
    coins = [p for p, ch in cells.items() if ch == "C"]
    if len(coins) > 16:
        return -1

    # The exit can't be an intermediate cell: the game ends once you step on it
    no_exit = {p: ("#" if ch == "E" else ch) for p, ch in cells.items()}
    from_start = distances(no_exit, start)
    from_coin = [distances(no_exit, c) for c in coins]
    to_exit = distances(cells, goal)

    n, INF = len(coins), 10**9
    dp = [[INF] * n for _ in range(1 << n)]       # dp[mask][i]: min steps to collect the coins in mask, ending at coin i.
    for i, c in enumerate(coins):
        if c in from_start:
            dp[1 << i][i] = from_start[c]

    best = 0
    for mask in range(1, 1 << n):
        for i in range(n):
            cur = dp[mask][i]
            if cur >= INF:
                continue
            if coins[i] in to_exit and cur + to_exit[coins[i]] <= budget:
                best = max(best, bin(mask).count("1"))
            for j in range(n):
                if mask >> j & 1:
                    continue
                d = from_coin[i].get(coins[j])
                if d is not None and cur + d < dp[mask | (1 << j)][j]:
                    dp[mask | (1 << j)][j] = cur + d
    return best