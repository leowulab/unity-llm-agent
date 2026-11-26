import argparse
import itertools
import json
import os
import random
import sys
from dataclasses import asdict
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from grid_agent.client import GameClient, GameError
from grid_agent.levels import load_levels
from grid_agent.oracle import best_coins
from grid_agent.runner import run_episode, run_random_episode


def key_of(model, level, mode, factor, hint, trial) -> str:
    return f"{model}|{level}|{mode}|{float(factor)}|{int(hint)}|{trial}"


def make_jobs(cfg: dict, level_ids: list[str]) -> list[dict]:
    jobs = []
    for model, level, mode, factor, hint in itertools.product(
        cfg["models"], level_ids, cfg["modes"], cfg["factors"], cfg["hints"]
    ):
        if model == "random" and not hint:
            continue                                   # Random player no have prompt, no need to repeat
        n = cfg.get("trials_by_model", {}).get(model, cfg["trials"])
        for trial in range(n):
            jobs.append(dict(model=model, level=level, mode=mode,
                             factor=float(factor), hint=bool(hint), trial=trial))
    return jobs


def estimate(optimal_steps, c0=1300, c1=420, out_per_turn=120, turn_factor=1.5):
    """Rough token estimate: full history is resent every turn, so input grows quadratically with turns. Constant taken from a measured Haiku run (14 turns ≈ 62k input)."""
    t = max(5, round(optimal_steps * turn_factor))
    return t, c0 * t + c1 * t * (t + 1) // 2, out_per_turn * t


def main() -> None:
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("config", help="experiment config file, e.g. experiments/smoke.json")
    ap.add_argument("--dry-run", action="store_true", help="only list the job queue and usage estimate; do not run")
    ap.add_argument("--limit", type=int, help="max number of runs")
    ap.add_argument("--max-input-tokens", type=int, help="stop once cumulative input tokens exceed this")
    ap.add_argument("--no-shuffle", action="store_true")
    ap.add_argument("--verbose", action="store_true", help="print every turn")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    by_id = {lv.id: lv for lv in load_levels()}
    level_ids = sorted(by_id) if cfg["levels"] == "all" else cfg["levels"]
    unknown = [i for i in level_ids if i not in by_id]
    if unknown:
        sys.exit(f"Unknown levels: {unknown}. Available: {sorted(by_id)}")

    jobs = make_jobs(cfg, level_ids)
    results_path = Path("results") / f"{cfg['name']}.jsonl"
    results_path.parent.mkdir(exist_ok=True)

    done = set()
    if results_path.exists():
        for line in results_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                done.add(key_of(r["model"], r["level"], r["mode"], r["factor"], r["hint"], r["trial"]))

    todo = [j for j in jobs if key_of(**j) not in done]
    print(f"{cfg['name']}: {len(jobs)} jobs, {len(jobs) - len(todo)} already done, {len(todo)} to run")
    if not args.no_shuffle:
        random.Random(0).shuffle(todo)          # Shuffle with a fixed seed so conditions don't cluster in one time slot
    if args.limit:
        todo = todo[:args.limit]

    if args.dry_run:
        per_model: dict[str, list[int]] = {}
        for j in todo:
            row = per_model.setdefault(j["model"], [0, 0, 0])
            row[0] += 1
            if j["model"] != "random":
                _, i, o = estimate(by_id[j["level"]].optimal_steps)
                row[1] += i
                row[2] += o
        print(f"\n{'model':<22}{'episodes':>9}{'est. input tok':>16}{'est. output tok':>17}")
        for m, (n, i, o) in per_model.items():
            print(f"{m:<22}{n:>9}{i:>16,}{o:>17,}")
        print("\n(Rough estimate: assumes turns ≈ 1.5× the optimal steps; actual depends on agent behavior.")
        print(" Check the Anthropic Console for real usage and per-model pricing.)")
        return

    if not todo:
        print("Nothing to do.")
        return

    needs_llm = any(j["model"] != "random" for j in todo)
    if needs_llm and not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set. Put it in agent/.env")
    llm = anthropic.Anthropic(max_retries=5) if needs_llm else None

    spent = errors = 0
    try:
        with GameClient(url=os.environ.get("GAME_WS_URL", "ws://127.0.0.1:8765")) as game, \
                results_path.open("a", encoding="utf-8") as out:
            for n, job in enumerate(todo, 1):
                lv = by_id[job["level"]]
                bc = best_coins(lv.cells(), lv.start, lv.exit, lv.max_steps(job["factor"]))
                common = dict(level=lv, factor=job["factor"], mode=job["mode"],
                              vision_radius=cfg.get("vision_radius", 2), trial=job["trial"], best_coins=bc)

                if job["model"] == "random":
                    r = run_random_episode(game, rng=random.Random(key_of(**job)), **common)
                else:
                    r = run_episode(
                        game, llm, model=job["model"], include_strategy_hint=job["hint"],
                        max_turns=cfg.get("max_turns", 80), out_dir=Path("runs") / cfg["name"],
                        verbose=args.verbose, **common,
                    )

                tag = (f"[{n}/{len(todo)}] {job['model']} {job['level']} {job['mode']} "
                       f"x{job['factor']} {'hint' if job['hint'] else 'nohint'} t{job['trial']}")

                if r.status == "error":
                    errors += 1
                    print(f"{tag} -> ERROR {r.error}")
                    if (r.error or "").startswith("GameError") or errors >= 3:
                        print("Stopping (Unity problem or repeated API errors). Fix it and rerun the same command to resume.")
                        break
                    continue

                errors = 0
                out.write(json.dumps(asdict(r), ensure_ascii=False) + "\n")
                out.flush()
                spent += r.input_tokens
                print(f"{tag} -> {r.status:<8} coins {r.coins}/{bc} steps {r.steps_used}/{r.max_steps} in={r.input_tokens:,}")

                if args.max_input_tokens and spent >= args.max_input_tokens:
                    print(f"Reached --max-input-tokens ({spent:,}). Rerun the same command to continue.")
                    break
    except GameError as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        print("\nInterrupted. Rerun the same command to resume.")


if __name__ == "__main__":
    main()