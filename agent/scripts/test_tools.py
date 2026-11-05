from grid_agent.client import GameClient
from grid_agent.prompts import build_system_prompt
from grid_agent.tools import TOOLS, execute_tool


def show(title: str, outcome) -> None:
    print(f"\n=== {title} (is_error={outcome.is_error}) ===")
    print(outcome.text)


def main() -> None:
    print("=== SYSTEM PROMPT ===")
    print(build_system_prompt("visible_only"))
    print("\n=== TOOLS ===", [t["name"] for t in TOOLS])

    with GameClient() as c:
        c.reset(seed=2, mode="visible_only")

        show("get_state", execute_tool(c, "get_state", {}))
        show("move up", execute_tool(c, "move", {"direction": "up"}))
        show("move left (撞牆,不該扣步數)", execute_tool(c, "move", {"direction": "left"}))
        show("invalid direction", execute_tool(c, "move", {"direction": "jump"}))
        show("missing direction", execute_tool(c, "move", {}))
        show("unknown tool", execute_tool(c, "teleport", {}))


if __name__ == "__main__":
    main()