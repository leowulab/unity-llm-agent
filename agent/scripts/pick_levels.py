import argparse
import math
from collections import Counter
from pathlib import Path

from grid_agent.client import GameClient
from grid_agent.oracle import DIRS, distances, parse_map


def neighbors(p):
    return [(p[0] + dx, p[1] + dy) for dx, dy in DIRS.values()]


def passable(cells, p) -> bool:
    return cells.get(p, "#") not in ("#", "?")


def load(client, seed):
    obs = client.reset(seed=seed, mode="explored", vision_radius=20)["observation"]
    cells = parse_map(obs["map"])
    if any(ch == "?" for ch in cells.values()):
        raise SystemExit("Map still has '?'. Apply the 6A′ server patch, or set GridView visionRadius to 20 before Play.")
    start = (obs["player"]["x"], obs["player"]["y"])
    goal = next((p for p, ch in cells.items() if ch == "E"), None)
    return cells, start, goal


def analyze(cells, start, goal, factor):
    ds, de = distances(cells, start), distances(cells, goal)
    if goal not in ds:
        return None  # exit unreachable
    opt = ds[goal]
    slack = max(opt, math.ceil(round(opt * factor, 6))) - opt  # extra steps allowed at this factor

    # Max coins collectable within optimal steps: DP over cells on shortest paths
    on_opt = sorted((p for p in ds if ds[p] + de[p] == opt), key=ds.get)
    best: dict = {}
    for p in on_opt:
        preds = [best[n] for n in neighbors(p) if n in best and ds[n] == ds[p] - 1]
        best[p] = (cells[p] == "C") + max(preds, default=0)

    # Detour cost per coin: extra steps vs. the shortest path (0 = on the way)
    costs = [ds[p] + de[p] - opt for p, ch in cells.items() if ch == "C" and p in ds]
    sealed = sum(ch == "C" and p not in ds for p, ch in cells.items())  # walled-in, unreachable coins

    w = max(x for x, _ in cells) + 1
    h = max(y for _, y in cells) + 1
    walls = sum(ch == "#" for (x, y), ch in cells.items() if 0 < x < w - 1 and 0 < y < h - 1)
    dead_ends = sum(
        1 for p in ds
        if p not in (start, goal) and sum(passable(cells, n) for n in neighbors(p)) == 1
    )
    manhattan = abs(goal[0] - start[0]) + abs(goal[1] - start[1])

    return dict(
        optimal=opt, detour=opt - manhattan, walls=walls, dead=dead_ends,
        coins=len(costs) + sealed, at_opt=best[goal],
        cheap=sum(0 < c <= slack for c in costs),  # off-path but affordable at this factor
        costly=sum(c > slack for c in costs),      # unaffordable even alone at this factor
        sealed=sealed, slack=slack,
    )


def to_rows(cells):
    w = max(x for x, _ in cells) + 1
    h = max(y for _, y in cells) + 1
    return ["".join("S" if cells[(x, y)] == "@" else cells[(x, y)] for x in range(w))
            for y in range(h - 1, -1, -1)]


BUCKETS = [
    ("control   no detour, few walls, coins on the way",
     lambda r: r["detour"] == 0 and r["sealed"] == 0 and r["at_opt"] >= 2,
     lambda r: (r["walls"], -r["at_opt"])),
    ("detour    detour of 4-8 steps",
     lambda r: 4 <= r["detour"] <= 8 and r["sealed"] == 0,
     lambda r: (-r["dead"], r["seed"])),
    ("maze      largest detours",
     lambda r: r["detour"] >= 10 and r["sealed"] == 0,
     lambda r: -r["detour"]),
    ("gamble    both affordable and unaffordable coins (trade-off)",
     lambda r: r["cheap"] >= 2 and r["costly"] >= 1 and r["sealed"] == 0,
     lambda r: (-(r["cheap"] + r["costly"]), r["seed"])),
    ("dead ends most dead ends (traps, backtracking)",
     lambda r: r["sealed"] == 0,
     lambda r: (-r["dead"], r["seed"])),
]

HEADER = f"{'seed':>5} {'optimal':>8} {'detour':>7} {'walls':>6} {'dead':>5} {'coins':>6} {'at_opt':>7} {'cheap':>6} {'costly':>7} {'sealed':>7}"


def fmt(r) -> str:
    return (f"{r['seed']:>5} {r['optimal']:>8} {r['detour']:>7} {r['walls']:>6} {r['dead']:>5} "
            f"{r['coins']:>6} {r['at_opt']:>7} {r['cheap']:>6} {r['costly']:>7} {r['sealed']:>7}")


def scan(client, n_seeds, factor, top):
    results, unreachable = [], 0
    for seed in range(1, n_seeds + 1):
        cells, start, goal = load(client, seed)
        r = analyze(cells, start, goal, factor) if goal else None
        if r is None:
            unreachable += 1
            continue
        r["seed"] = seed
        results.append(r)

    print(f"scanned {n_seeds} seeds | unreachable exit: {unreachable} | "
          f"with sealed coins: {sum(r['sealed'] > 0 for r in results)}")
    hist = Counter(r["detour"] for r in results)
    print("detour histogram:", "  ".join(f"{k}:{hist[k]}" for k in sorted(hist)))
    print(f"(cheap / costly use step factor {factor}: cheap = off-path but affordable alone at this factor)\n")

    for title, keep, key in BUCKETS:
        picks = sorted((r for r in results if keep(r)), key=key)[:top]
        print(f"[{title}]")
        if picks:
            print(HEADER)
            for r in picks:
                print(fmt(r))
        else:
            print("  (none)  → relax the filter, or raise GridGame wall density and rescan")
        print()


def show(client, seeds, factor):
    for seed in seeds:
        cells, start, goal = load(client, seed)
        r = analyze(cells, start, goal, factor) if goal else None
        print(f"=== seed {seed} ===")
        if r is None:
            print("exit unreachable\n")
            continue
        r["seed"] = seed
        print(HEADER)
        print(fmt(r))
        h = max(y for _, y in cells) + 1
        for i, row in enumerate(to_rows(cells)):
            print(f"y={h - 1 - i}  {row}")
        print()


def export(client, items, out_dir, force):
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    for item in items:
        name, seed = item.split("=")
        cells, start, goal = load(client, int(seed))
        if goal is None or analyze(cells, start, goal, 1.5) is None:
            print(f"skip {name}: seed {seed} has an unreachable exit")
            continue
        path = folder / f"{name}.txt"
        if path.exists() and not force:
            print(f"skip {name}: {path} exists (use --force to overwrite)")
            continue
        path.write_text("\n".join(to_rows(cells)) + "\n", encoding="utf-8")
        print(f"wrote {path}  (seed {seed})")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=300)
    ap.add_argument("--factor", type=float, default=1.5, help="step factor for cheap/costly")
    ap.add_argument("--top", type=int, default=5, help="levels shown per bucket")
    ap.add_argument("--show", type=int, nargs="*", metavar="SEED", help="print map and stats for the given seeds")
    ap.add_argument("--export", nargs="*", metavar="NAME=SEED", help="save seeds as level files, e.g. L1_control=12")
    ap.add_argument("--out", default="levels")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    with GameClient() as c:
        if args.show is not None:
            show(c, args.show, args.factor)
        elif args.export is not None:
            export(c, args.export, args.out, args.force)
        else:
            scan(c, args.seeds, args.factor, args.top)


if __name__ == "__main__":
    main()
