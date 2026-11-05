import argparse
import random

from grid_agent.client import GameClient
from grid_agent.tools import execute_tool

DIRECTIONS = ["up", "down", "left", "right"]


def run_episode(client: GameClient, seed: int, mode: str, max_calls: int, rng: random.Random) -> dict:
    obs = client.reset(seed=seed, mode=mode)["observation"]
    calls = 0
    while obs["status"] == "playing" and calls < max_calls:
        outcome = execute_tool(client, "move", {"direction": rng.choice(DIRECTIONS)})
        calls += 1
        obs = outcome.raw["observation"]

    status = obs["status"] if obs["status"] != "playing" else "timeout"
    return {
        "seed": seed,
        "status": status,
        "coins": obs["coins_collected"],
        "steps_used": obs["steps_used"],
        "calls": calls,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=20)
    ap.add_argument("--mode", default="visible_only", choices=["visible_only", "explored"])
    ap.add_argument("--max-calls", type=int, default=500)
    ap.add_argument("--rng-seed", type=int, default=0)
    args = ap.parse_args()

    rng = random.Random(args.rng_seed)
    results = []
    with GameClient() as client:
        for seed in range(1, args.episodes + 1):
            r = run_episode(client, seed, args.mode, args.max_calls, rng)
            results.append(r)
            print(f"seed={r['seed']:>3}  {r['status']:<8} coins={r['coins']:>2}  "
                  f"steps={r['steps_used']:>3}  calls={r['calls']:>3}")

    wins = sum(r["status"] == "won" for r in results)
    n = len(results)
    print(f"\nwins: {wins}/{n}  avg coins: {sum(r['coins'] for r in results) / n:.2f}  "
          f"avg steps: {sum(r['steps_used'] for r in results) / n:.1f}")


if __name__ == "__main__":
    main()