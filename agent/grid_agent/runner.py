from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import anthropic

from .client import GameClient, GameError
from .formatting import format_observation
from .prompts import build_system_prompt
from .tools import TOOLS, execute_tool


@dataclass
class EpisodeResult:
    model: str
    seed: int
    mode: str
    # won / lost / timeout / stuck / no_tool_call / max_tokens / error
    status: str = "running"
    coins: int = 0
    steps_used: int = 0
    turns: int = 0              # Number of LLM calls / LLM 呼叫次數
    tool_calls: int = 0
    wall_bumps: int = 0         # Valid action but no movement (hit a wall) / 合法但沒移動(撞牆)
    invalid_calls: int = 0      # Invalid request (wrong direction, unknown tool) / 請求不合法(方向錯誤、未知工具)
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    error: str | None = None
    total_coins: int = 0
    max_steps: int = 0


def _say(verbose: bool, text: str) -> None:
    if verbose:
        print(text, flush=True)


def run_episode(
    game: GameClient,
    llm: anthropic.Anthropic,
    *,
    model: str,
    seed: int,
    mode: str = "visible_only",
    vision_radius: int = 2,          # Must match the visionRadius in Unity GridView / 必須與 Unity GridView 的 visionRadius 一致
    include_strategy_hint: bool = True,
    max_turns: int = 80,
    max_stuck: int = 8,
    max_tokens: int = 2048,
    out_dir: str | Path | None = "runs",
    verbose: bool = True,
) -> EpisodeResult:
    started = time.time()
    result = EpisodeResult(model=model, seed=seed, mode=mode)
    system = ""
    turns_log: list[dict] = []
    obs: dict | None = None

    try:
        reset = game.reset(seed=seed, mode=mode)
        obs = reset["observation"]
        vision_radius = reset.get("vision_radius", vision_radius)
        result.total_coins = reset.get("total_coins", 0)
        result.max_steps = reset.get("max_steps", 0)
        system = build_system_prompt(mode, vision_radius, include_strategy_hint)
        messages: list[dict] = [{
            "role": "user",
            "content": "The game has started. Current state:\n" + format_observation(obs),
        }]
        _say(verbose, f"--- {model} | seed={seed} | mode={mode} ---")
        _say(verbose, format_observation(obs) + "\n")

        stuck = 0
        nudges = 0

        for turn in range(1, max_turns + 1):
            response = llm.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system,
                tools=TOOLS,
                tool_choice={"type": "auto", "disable_parallel_tool_use": True},
                messages=messages,
            )
            result.turns = turn
            result.input_tokens += response.usage.input_tokens
            result.output_tokens += response.usage.output_tokens

            thought = "\n".join(b.text for b in response.content if b.type == "text").strip()
            tool_uses = [b for b in response.content if b.type == "tool_use"]
            entry = {
                "turn": turn,
                "thought": thought,
                "stop_reason": response.stop_reason,
                "usage": {"input": response.usage.input_tokens, "output": response.usage.output_tokens},
                "tool_calls": [],
            }
            turns_log.append(entry)
            _say(verbose, f"[turn {turn:>2}] {thought[:300]}" if thought else f"[turn {turn:>2}] (no text)")

            if response.stop_reason == "max_tokens":
                result.status = "max_tokens"
                break

            messages.append({"role": "assistant", "content": response.content})

            if not tool_uses:
                nudges += 1
                if nudges > 3:
                    result.status = "no_tool_call"
                    break
                messages.append({
                    "role": "user",
                    "content": "The game is not over yet. Call a tool to continue.",
                })
                continue
            nudges = 0

            tool_results = []
            moved_this_turn = False
            for tu in tool_uses:
                outcome = execute_tool(game, tu.name, tu.input)
                result.tool_calls += 1
                raw = outcome.raw

                if outcome.is_error:
                    result.invalid_calls += 1
                if raw and raw.get("observation"):
                    obs = raw["observation"]
                if raw and raw.get("success"):
                    moved_this_turn = True
                if tu.name == "move" and raw and raw.get("ok") and not raw.get("success"):
                    result.wall_bumps += 1

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tu.id,
                    "content": outcome.text,
                    "is_error": outcome.is_error,
                })
                entry["tool_calls"].append({
                    "name": tu.name,
                    "input": tu.input,
                    "result": outcome.text,
                    "is_error": outcome.is_error,
                })

                event = raw.get("event") if raw else "error"
                p = obs["player"]
                entry["tool_calls"].append({
                    "name": tu.name,
                    "input": tu.input,
                    "result": outcome.text,
                    "is_error": outcome.is_error,
                    "event": event,
                    "pos": [p["x"], p["y"]],
                    "steps_left": obs["steps_left"],
                    "coins": obs["coins_collected"],
                })
                _say(verbose,
                     f"          -> {tu.name}({tu.input.get('direction', '')}) => {event} | "
                     f"pos=({p['x']},{p['y']}) coins={obs['coins_collected']} steps_left={obs['steps_left']}")

            if obs["status"] != "playing":
                result.status = obs["status"]          # won / lost
                break

            stuck = 0 if moved_this_turn else stuck + 1
            if stuck >= max_stuck:
                result.status = "stuck"
                break

            # Put all tool_results from the same turn in a single user message / 同一回合的所有 tool_result 放在同一則 user 訊息
            messages.append({"role": "user", "content": tool_results})

        if result.status == "running":
            result.status = "timeout"

    except (GameError, anthropic.APIError) as e:
        result.status = "error"
        result.error = f"{type(e).__name__}: {e}"

    finally:
        if obs is not None:
            result.coins = obs["coins_collected"]
            result.steps_used = obs["steps_used"]
        result.seconds = round(time.time() - started, 1)

        if out_dir is not None:
            folder = Path(out_dir)
            folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            path = folder / f"{stamp}_{model}_{mode}_seed{seed}.json"
            path.write_text(
                json.dumps(
                    {"result": asdict(result), "system_prompt": system, "turns": turns_log},
                    ensure_ascii=False, indent=2,
                ),
                encoding="utf-8",
            )
            _say(verbose, f"\nTranscript saved: {path}")

    return result