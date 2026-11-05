from __future__ import annotations

from dataclasses import dataclass

from .client import GameClient
from .formatting import format_response


@dataclass
class ToolOutcome:
    text: str            # tool_result content for the LLM / 給 LLM 看的 tool_result 內容
    is_error: bool       # Whether the error is an "invalid request" error / 是否為「請求不合法」類錯誤
    raw: dict | None     # Raw Unity response, used for logging by the Runner / Unity 的原始回應,給 Runner 記錄用


# Anthropic Tool Use Format. When switching to another API provider, only this structure needs to be converted. / 格式。換別家 API 時只需要轉換這個結構。
TOOLS = [
    {
        "name": "move",
        "description": (
            "Move the player one tile in the given direction. "
            "'up' increases y, 'down' decreases y, 'left' decreases x, 'right' increases x. "
            "A successful move costs 1 step. Moving into a wall does nothing and costs no step. "
            "Returns what happened plus the updated map and status."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "direction": {
                    "type": "string",
                    "enum": ["up", "down", "left", "right"],
                    "description": "Direction to move.",
                }
            },
            "required": ["direction"],
        },
    },
    {
        "name": "get_state",
        "description": (
            "Return the current map and status without moving. "
            "Rarely needed, because move already returns the updated state."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
]


def execute_tool(client: GameClient, name: str, args: dict) -> ToolOutcome:
    """Execute a single tool call. Connection-level errors (GameError) are not caught and are handled by the caller, which decides whether to abort."""
    """執行一次工具呼叫。連線層錯誤(GameError)不會被捕捉,由呼叫端決定是否中止。"""
    if name == "move":
        resp = client.move(args.get("direction"))
    elif name == "get_state":
        resp = client.get_state()
    else:
        valid = ", ".join(t["name"] for t in TOOLS)
        return ToolOutcome(f"ERROR [unknown_tool]: '{name}'. Available tools: {valid}.", True, None)

    text, is_error = format_response(resp)
    return ToolOutcome(text, is_error, resp)