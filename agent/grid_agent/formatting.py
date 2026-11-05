from __future__ import annotations


def format_observation(obs: dict) -> str:
    p = obs["player"]
    exit_pos = obs.get("exit_position")
    exit_txt = f"({exit_pos['x']}, {exit_pos['y']})" if exit_pos else "not visible"

    lines = []
    if obs["status"] == "won":
        lines.append("GAME OVER: you reached the exit. You won.")
    elif obs["status"] == "lost":
        lines.append("GAME OVER: you ran out of steps. You lost.")

    lines.append(
        f"Status: {obs['status']} | Position: ({p['x']}, {p['y']}) | "
        f"Coins: {obs['coins_collected']} | Steps left: {obs['steps_left']} | Exit: {exit_txt}"
    )
    lines.append("Map:")
    lines.extend(obs["map"])
    return "\n".join(lines)


def format_response(resp: dict) -> tuple[str, bool]:
    """Return (for LLM's word) / 回傳 (給 LLM 的文字, is_error)。"""
    if not resp.get("ok"):
        return f"ERROR [{resp.get('error')}]: {resp.get('message')}", True

    parts = []
    if "event" in resp:
        moved = "moved" if resp.get("success") else "did NOT move"
        parts.append(f"Result: {resp['event']} ({moved}). {resp.get('message', '')}".strip())
    if resp.get("observation"):
        parts.append(format_observation(resp["observation"]))
    return "\n".join(parts), False