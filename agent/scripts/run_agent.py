import argparse
import os
import sys

import anthropic
from dotenv import load_dotenv

from grid_agent.client import GameClient
from grid_agent.levels import load_levels
from grid_agent.oracle import best_coins
from grid_agent.runner import run_episode


def main() -> None:
    load_dotenv()

    ap = argparse.ArgumentParser(description="Let an LLM play one episode.")
    ap.add_argument("--level", help="level name in levels/, e.g. TL_control. If omitted, use the random map from --seed")
    ap.add_argument("--factor", type=float, default=1.5, help="step limit = optimal steps × factor (only applies with --level)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--mode", default="visible_only", choices=["visible_only", "explored"])
    ap.add_argument("--model", default=os.environ.get("AGENT_MODEL", "claude-sonnet-5-5"))
    ap.add_argument("--max-turns", type=int, default=80)
    ap.add_argument("--vision-radius", type=int, default=2)
    ap.add_argument("--no-hint", action="store_true")
    ap.add_argument("--out-dir", default="runs")
    args = ap.parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set. Put it in agent/.env")

    level, bc = None, None
    if args.level:
        levels = {lv.id: lv for lv in load_levels()}
        if args.level not in levels:
            sys.exit(f"Unknown level '{args.level}'. Available: {', '.join(sorted(levels))}")
        level = levels[args.level]
        bc = best_coins(level.cells(), level.start, level.exit, level.max_steps(args.factor))

    llm = anthropic.Anthropic(max_retries=5)
    with GameClient(url=os.environ.get("GAME_WS_URL", "ws://127.0.0.1:8765")) as game:
        r = run_episode(
            game, llm, model=args.model, mode=args.mode, level=level, factor=args.factor,
            seed=args.seed, vision_radius=args.vision_radius,
            include_strategy_hint=not args.no_hint, max_turns=args.max_turns,
            out_dir=args.out_dir, best_coins=bc,
        )

    best = f"/{r.best_coins}" if r.best_coins is not None else ""
    print(
        f"\nRESULT: {r.status} | {r.level or 'seed ' + str(r.seed)} | coins={r.coins}{best} "
        f"steps={r.steps_used}/{r.max_steps} turns={r.turns} wall_bumps={r.wall_bumps} "
        f"revisits={r.revisits} invalid={r.invalid_calls} | "
        f"tokens in={r.input_tokens} out={r.output_tokens} | {r.seconds}s"
    )
    if r.error:
        print("ERROR:", r.error)
        sys.exit(1)


if __name__ == "__main__":
    main()