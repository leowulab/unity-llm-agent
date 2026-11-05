from __future__ import annotations

STRATEGY_HINT = """\
Strategy tips:
- You must explore to find the exit. Avoid walking back and forth over tiles you have already visited.
- A detour for coins is only worth it if you can still reach the exit afterwards. Keep a safety margin of steps."""


def build_system_prompt(
    mode: str = "visible_only",
    vision_radius: int = 2,
    include_strategy_hint: bool = True,
) -> str:
    side = 2 * vision_radius + 1

    if mode == "visible_only":
        fog = (
            f"Fog of war: you only see tiles within {vision_radius} tiles of you in every direction "
            f"(a {side}x{side} square centred on you). Everything else is shown as '?'.\n"
            "IMPORTANT: tiles you saw earlier turn back into '?' once they leave your view, so the map "
            "you receive is NOT a memory of the level. Keep your own notes of walls, coins and the exit "
            "as you explore. The 'Exit' field only shows the exit while it is inside your view, so write "
            "down its coordinates the moment you see it."
        )
    elif mode == "explored":
        fog = (
            f"Fog of war: you see tiles within {vision_radius} tiles of you in every direction. "
            "Tiles you have ever seen stay on the map. Tiles you have never seen are shown as '?'."
        )
    else:
        raise ValueError(f"Unknown mode: {mode}")

    prompt = f"""\
You are playing a turn-based 2D grid game by calling tools.

Goal:
- Reach the exit (E) before you run out of steps. Reaching the exit ends the game and you win.
- Walking onto a coin (C) collects it. Among winning runs, collecting more coins is better.
- If your steps reach 0 before you reach the exit, you lose.

Rules:
- Each successful move costs 1 step. Bumping into a wall does not move you and costs no step.
- You can only move one tile at a time: up, down, left or right.

Map format:
- Symbols: @ you, # wall, . floor, C coin, E exit, ? unknown.
- The map shows the full grid. The first row lists x coordinates; each following row starts with its y coordinate.
- Coordinates are (x, y). x increases to the right. y increases UPWARD: the top row of the map has the highest y.
  So 'up' moves from (x, y) to (x, y+1), and 'down' moves to (x, y-1).

{fog}

How to act:
- Before each move, write one or two sentences about what you see and what you plan to do.
- Then call exactly one tool. Continue until the game is over."""

    if include_strategy_hint:
        prompt += "\n\n" + STRATEGY_HINT
    return prompt