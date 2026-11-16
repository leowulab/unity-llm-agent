import argparse

from grid_agent.client import GameClient
from grid_agent.levels import load_levels, reset_to_level
from grid_agent.oracle import parse_map, shortest_path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pause", action="store_true",
                    help="pause after each level loads so it can be inspected in Unity")
    args = ap.parse_args()

    levels = load_levels()  # raises on file errors (size, S/E, unreachable exit)
    print(f"{'level':<16}{'optimal':>8}{'coins':>7}  start -> exit")
    for lv in levels:
        print(f"{lv.id:<16}{lv.optimal_steps:>8}{lv.total_coins:>7}  {lv.start} -> {lv.exit}")

    problems: list[str] = []
    with GameClient() as c:
        # Unity must reject invalid levels
        good = list(levels[0].rows)
        bad_cases = {
            "9 rows": good[:-1],
            "unknown char": [r if i != 3 else r[:4] + "X" + r[5:] for i, r in enumerate(good)],
            "two exits": [r if i != 3 else r[:4] + "E" + r[5:] for i, r in enumerate(good)],
        }
        for name, rows in bad_cases.items():
            resp = c.call("reset", level=rows, max_steps=40)
            if resp.get("ok") or resp.get("error") != "invalid_level":
                problems.append(f"bad level '{name}' was not rejected: {resp}")

        for lv in levels:
            # 1. Max vision: Unity's map must match the file (also catches flipped Y axis)
            r = reset_to_level(c, lv, factor=1.0, mode="explored", vision_radius=20)
            obs = r["observation"]
            seen = parse_map(obs["map"])
            want = {pos: ("@" if ch == "S" else ch) for pos, ch in lv.cells().items()}
            if seen != want:
                diff = [p for p in want if seen.get(p) != want[p]]
                problems.append(f"{lv.id}: map mismatch at {diff[:5]}")
                continue
            if r["config"]["max_steps"] != lv.optimal_steps or obs["steps_left"] != lv.optimal_steps:
                problems.append(f"{lv.id}: max_steps={r['config']['max_steps']}, expected {lv.optimal_steps}")

            if args.pause:
                input(f"[{lv.id}] Check the Unity view, then press Enter...")

            # 2. Walk the shortest path: must win exactly on the last step
            path = shortest_path(seen, lv.start, lv.exit)
            final = None
            for d in path:
                final = c.move(d)["observation"]
            if final["status"] != "won" or final["steps_used"] != lv.optimal_steps:
                problems.append(f"{lv.id}: replay ended {final['status']} after {final['steps_used']} steps")

            # 3. With one step less, the same path must lose
            if lv.optimal_steps > 1:
                c.reset(mode="explored", level=list(lv.rows),
                        max_steps=lv.optimal_steps - 1, vision_radius=20)
                for d in path:
                    final = c.move(d)["observation"]
                    if final["status"] != "playing":
                        break
                if final["status"] != "lost":
                    problems.append(f"{lv.id}: with one step less the run ended {final['status']}")

    print(f"\nproblems: {len(problems)}")
    for p in problems:
        print(" -", p)


if __name__ == "__main__":
    main()
