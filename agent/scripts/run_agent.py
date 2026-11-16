import argparse
import os
import sys

import anthropic
from dotenv import load_dotenv

from grid_agent.client import GameClient
from grid_agent.runner import run_episode


def main() -> None:
    load_dotenv()

    ap = argparse.ArgumentParser(description="Let an LLM play one episode of the grid game.")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--mode", default="visible_only", choices=["visible_only", "explored"])
    ap.add_argument("--model", default=os.environ.get("AGENT_MODEL", "claude-sonnet-5-5"))
    ap.add_argument("--max-turns", type=int, default=80)
    ap.add_argument("--vision-radius", type=int, default=2, help="Must match Unity's visionRadius.")
    ap.add_argument("--no-hint", action="store_true", help="Remove the strategy tips from the prompt.")
    ap.add_argument("--out-dir", default="runs")
    args = ap.parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set. Put it in agent/.env")

    llm = anthropic.Anthropic(max_retries=5)

    with GameClient(url=os.environ.get("GAME_WS_URL", "ws://127.0.0.1:8765")) as game:
        r = run_episode(
            game, llm,
            model=args.model,
            seed=args.seed,
            mode=args.mode,
            vision_radius=args.vision_radius,
            include_strategy_hint=not args.no_hint,
            max_turns=args.max_turns,
            out_dir=args.out_dir,
        )

    print( #/{r.total_coins}
        f"\nRESULT: {r.status} | coins={r.coins} steps={r.steps_used} turns={r.turns} "
        f"wall_bumps={r.wall_bumps} invalid={r.invalid_calls} | "
        f"tokens in={r.input_tokens} out={r.output_tokens} | {r.seconds}s"
    )
    if r.error:
        print("ERROR:", r.error)
        sys.exit(1)


if __name__ == "__main__":
    main()