from __future__ import annotations

import json
import random
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import anthropic

from .client import GameClient, GameError
from .formatting import format_observation
from .levels import Level, reset_to_level
from .prompts import build_system_prompt
from .tools import TOOLS, execute_tool
from dataclasses import asdict, dataclass, field

DIRECTIONS = ["up", "down", "left", "right"]


@dataclass
class EpisodeResult:
    model: str
    mode: str
    level: str | None = None
    seed: int | None = None
    factor: float | None = None
    hint: bool = True
    trial: int = 0
    status: str = "running"       # won / lost / timeout / stuck / no_tool_call / max_tokens / error
    coins: int = 0
    steps_used: int = 0
    max_steps: int = 0
    optimal_steps: int | None = None
    total_coins: int | None = None
    best_coins: int | None = None  # Optimal coin count under this step limit (closed-form)
    turns: int = 0                 # Number of LLM calls (number of moves for the random player)
    text_turns: int = 0            # Number of turns that include explanatory text
    tool_calls: int = 0
    wall_bumps: int = 0
    invalid_calls: int = 0
    revisits: int = 0              # Number of times the player steps back onto an already visited cell
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    error: str | None = None
    path: list = field(default_factory=list)   # walked through in order [x, y](including start point)


def _say(verbose: bool, text: str) -> None:
    if verbose:
        print(text, flush=True)


def _begin(game, result, *, level, factor, seed, mode, vision_radius):
    """Reset and record this run's basic info in result. Returns (observation, vision radius Unity actually applied)."""
    if level is not None:
        resp = reset_to_level(game, level, factor=factor, mode=mode, vision_radius=vision_radius)
        result.optimal_steps = level.optimal_steps
        result.total_coins = level.total_coins
    else:
        resp = game.reset(seed=seed, mode=mode, vision_radius=vision_radius)
    result.max_steps = resp["config"]["max_steps"]
    return resp["observation"], resp["config"]["vision_radius"]


def _save(out_dir, result, system, turns_log, verbose) -> None:
    if out_dir is None:
        return
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    label = result.level or f"seed{result.seed}"
    path = folder / f"{stamp}_{result.model}_{result.mode}_{label}_t{result.trial}.json"
    path.write_text(
        json.dumps({"result": asdict(result), "system_prompt": system, "turns": turns_log},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _say(verbose, f"Transcript saved: {path}")


def run_episode(
    game: GameClient,
    llm: anthropic.Anthropic,
    *,
    model: str,
    mode: str = "visible_only",
    level: Level | None = None,
    factor: float = 1.5,
    seed: int | None = None,
    vision_radius: int = 2,
    include_strategy_hint: bool = True,
    max_turns: int = 80,
    max_stuck: int = 8,
    max_tokens: int = 2048,
    out_dir: str | Path | None = "runs",
    verbose: bool = True,
    trial: int = 0,
    best_coins: int | None = None,
) -> EpisodeResult:
    started = time.time()
    result = EpisodeResult(
        model=model, mode=mode, level=level.id if level else None, seed=seed,
        factor=factor if level else None, hint=include_strategy_hint,
        trial=trial, best_coins=best_coins,
    )
    system = ""
    turns_log: list[dict] = []
    obs: dict | None = None

    try:
        obs, radius = _begin(game, result, level=level, factor=factor, seed=seed,
                             mode=mode, vision_radius=vision_radius)
        system = build_system_prompt(mode, radius, include_strategy_hint)
        messages: list[dict] = [{
            "role": "user",
            "content": "The game has started. Current state:\n" + format_observation(obs),
        }]
        _say(verbose, f"--- {model} | {result.level or seed} | {mode} | max_steps={result.max_steps} ---")
        _say(verbose, format_observation(obs) + "\n")

        p = obs["player"]
        visited = {(p["x"], p["y"])}
        result.path.append([p["x"], p["y"]])
        stuck = nudges = 0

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
            if thought:
                result.text_turns += 1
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
                messages.append({"role": "user",
                                 "content": "The game is not over yet. Call a tool to continue."})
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
                    p = obs["player"]
                    here = (p["x"], p["y"])
                    if here in visited:
                        result.revisits += 1
                    visited.add(here)
                    result.path.append([here[0], here[1]])
                if tu.name == "move" and raw and raw.get("ok") and not raw.get("success"):
                    result.wall_bumps += 1

                tool_results.append({
                    "type": "tool_result", "tool_use_id": tu.id,
                    "content": outcome.text, "is_error": outcome.is_error,
                })
                entry["tool_calls"].append({
                    "name": tu.name, "input": tu.input,
                    "result": outcome.text, "is_error": outcome.is_error,
                })

                p = obs["player"]
                event = raw.get("event") if raw else "error"
                _say(verbose, f"          -> {tu.name}({tu.input.get('direction', '')}) => {event} | "
                              f"pos=({p['x']},{p['y']}) coins={obs['coins_collected']} steps_left={obs['steps_left']}")

            if obs["status"] != "playing":
                result.status = obs["status"]          # won / lost
                break

            stuck = 0 if moved_this_turn else stuck + 1
            if stuck >= max_stuck:
                result.status = "stuck"
                break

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
        _save(out_dir, result, system, turns_log, verbose)

    return result


def run_random_episode(
    game: GameClient,
    *,
    level: Level,
    factor: float,
    mode: str = "visible_only",
    vision_radius: int = 2,
    trial: int = 0,
    rng: random.Random | None = None,
    max_calls: int = 500,
    best_coins: int | None = None,
) -> EpisodeResult:
    """Random player: same tool path, no LLM calls, used as a lower-bound baseline."""
    started = time.time()
    rng = rng or random.Random()
    result = EpisodeResult(model="random", mode=mode, level=level.id, factor=factor,
                           trial=trial, best_coins=best_coins)
    obs: dict | None = None
    try:
        obs, _ = _begin(game, result, level=level, factor=factor, seed=None,
                        mode=mode, vision_radius=vision_radius)
        p = obs["player"]
        visited = {(p["x"], p["y"])}
        result.path.append([p["x"], p["y"]])

        while obs["status"] == "playing" and result.tool_calls < max_calls:
            outcome = execute_tool(game, "move", {"direction": rng.choice(DIRECTIONS)})
            result.tool_calls += 1
            raw = outcome.raw
            obs = raw["observation"]
            if raw.get("success"):
                p = obs["player"]
                here = (p["x"], p["y"])
                if here in visited:
                    result.revisits += 1
                visited.add(here)
                result.path.append([here[0], here[1]])
            else:
                result.wall_bumps += 1

        result.turns = result.tool_calls
        result.status = obs["status"] if obs["status"] != "playing" else "timeout"

    except GameError as e:
        result.status = "error"
        result.error = f"GameError: {e}"

    finally:
        if obs is not None:
            result.coins = obs["coins_collected"]
            result.steps_used = obs["steps_used"]
        result.seconds = round(time.time() - started, 1)

    return result