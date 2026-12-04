# Unity LLM Agent

**Can an LLM play a game just by calling tools?** This project builds a small grid game in Unity, connects it to an LLM agent over WebSocket, and measures how well different agents play it.

<!-- <details>
<summary>繁體中文簡介</summary>

用 Unity 做一個 2D 格子遊戲(吃金幣、找出口,有戰爭迷霧與步數限制),讓 LLM Agent 透過 WebSocket 與工具呼叫(tool use)來玩,並用 6 張固定關卡、隨機玩家基準與統計指標來評估表現。

目前用 Claude Haiku 5.5 完成第一輪實驗:30 局贏 25 局(83%),隨機玩家 180 局全輸。唯一明顯失敗的關卡是 `TR_gamble`,因為戰爭迷霧下看不到出口,Agent 容易為了金幣繞路而耗盡步數。

</details> -->

![Agent trajectories on the all maps](docs/images/exp1_models_paths_claude-haiku-5-5.png)

*Five runs of Claude Haiku 5.5 on one level (green solid = win, red dashed = loss). Yellow dots are coins, green is the exit, blue is the start.*

---

## The game

- A 10×10 grid. The player starts at the bottom-left, collects coins (`C`) and must reach the exit (`E`).
- **Step budget:** the player can only take `ceil(shortest path × factor)` steps. Running out of steps is a loss. The main experiment uses a factor of 1.5.
- **Fog of war:** the player only sees tiles within 2 squares. In `visible_only` mode, tiles that leave the view turn back into `?`, so the agent has to remember the map itself.
- Walking into a wall costs nothing.
- Reaching the exit wins the game. Among wins, more coins is better.

## How it works

```mermaid
flowchart LR
    U[Unity game] <-->|WebSocket + JSON| A[Python agent runner]
    A <-->|tool calls| L[LLM API]
```

1. **Unity** runs the game rules and a small WebSocket server (no external packages).
2. The **Python runner** turns the game state into text, asks the LLM what to do, and sends the chosen move back to Unity.
3. The LLM only sees text and two tools, `move(direction)` and `get_state()`. It never sees a screenshot.

What the agent sees after each move (abridged):

```
Result: coin (moved). Moved Up and collected a coin.
Status: playing | Position: (1, 2) | Coins: 1 | Steps left: 10 | Exit: not visible
Map:
   | 0 1 2 3 4 5 6 7 8 9
 ...
 3 | # C . . ? ? ? ? ? ?
 2 | # @ . # ? ? ? ? ? ?
 1 | # . . . ? ? ? ? ? ?
 0 | # # # # ? ? ? ? ? ?
```

`@` is the player, `#` a wall, `.` floor, `C` a coin, `E` the exit, and `?` an unknown tile. Coordinates are `(x, y)` and `y` increases upward.

The protocol is plain JSON over WebSocket:

```json
{"id": 1, "cmd": "move", "direction": "up"}
{"id": 2, "cmd": "reset", "level": ["##########", "..."], "max_steps": 21, "vision_radius": 2, "mode": "visible_only"}
```

## Levels

Six levels, picked from generated maps by a script and saved as text files in `agent/levels/`. `TL` means the exit is in the top-left corner, `TR` means top-right.

| Level | Shortest path | Coins | Step budget (×1.5) | Max coins within budget | What it tests |
|---|---|---|---|---|---|
| `TL_control` | 7 | 8 | 11 | 4 | Short, direct route |
| `TL_gamble` | 9 | 9 | 14 | 2 | Many coins, little spare budget |
| `TL_maze` | 17 | 7 | 26 | 5 | Long detour around walls |
| `TR_control` | 14 | 9 | 21 | 7 | Coins along the way |
| `TR_detour` | 22 | 3 | 33 | 3 | Navigation and exploration |
| `TR_gamble` | 14 | 10 | 21 | 6 | Coins that tempt the agent off the route |

## How agents are scored

- **Win rate** with a 95% Wilson confidence interval.
- **Score:** a win counts as `coins collected ÷ best possible coins within the budget`, a loss counts as 0. The best possible value is computed exactly.
- **Step efficiency:** `shortest path ÷ steps used`, only for wins.
- Wall bumps, revisited tiles, number of turns and token usage per episode.

A random player runs on the same levels as the lower bound.

## Results so far

First experiment: step budget ×1.5, `visible_only` mode, 5 trials per level, Claude Haiku 5.5.

| | Episodes | Win rate | Score |
|---|---|---|---|
| Claude Haiku 5.5 | 30 | **83%** (25 of 30, 95% CI 66% to 93%) | 0.69 |
| Random player | 180 | 0% (95% CI 0% to 2%) | 0.00 |

| Level | Wins (of 5) | Score |
|---|---|---|
| `TL_control` | 5 | 0.75 |
| `TL_gamble` | 4 | 0.60 |
| `TL_maze` | 5 | 0.76 |
| `TR_control` | 5 | 0.97 |
| `TR_detour` | 5 | 0.93 |
| `TR_gamble` | **1** | 0.13 |

What stands out:

- **Navigation is solid.** Across 30 episodes the agent bumped into a wall once, and its winning runs used about 23% more steps than the shortest path (efficiency 0.81).
- **`TR_gamble` is the hard one.** In the trajectory plot above, the runs share the same route up to a junction. The four losing runs then leave it to chase coins in side areas and run out of steps. At that point the exit is outside the 2-tile view, so the agent cannot check whether a detour is affordable.
- **Cautious play lowers the score.** On levels with little spare budget the agent skips coins that would use up every remaining step. That is a reasonable choice, so win rate is the main metric and score is secondary.

Caveats: one model so far, and only 5 runs per level, so the per-level numbers are descriptive rather than conclusive.

## Quick start

**Requirements:** Unity 2022 LTS or newer, Python 3.10+, and an Anthropic API key. The agent runs call a paid API.

**1. Start the game.** Open the `unity/` folder with Unity Hub, open the scene and press Play. The console should show `[GameServer] Listening on ws://127.0.0.1:8765/`.

**2. Set up the agent.**

```bash
cd agent
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[analysis]"
cp .env.example .env               # then put your ANTHROPIC_API_KEY in .env
```

**3. Try it.**

```bash
python scripts/check_suite.py                       # verify the levels against the running game
python scripts/run_agent.py --level TL_control --factor 1.5 --model claude-haiku-5-5
```

**4. Run an experiment.** Check the estimated token usage first, then run with a safety limit.

```bash
python scripts/run_experiment.py experiments/smoke.json --dry-run
python scripts/run_experiment.py experiments/exp1_haiku.json --max-input-tokens 3000000
python scripts/analyze.py results/exp1_models.jsonl
python scripts/plot_paths.py results/exp1_models.jsonl
```

Results are appended to `agent/results/<name>.jsonl`. If a run is interrupted, run the same command again and it continues where it stopped.

## Project layout

```
unity-llm-agent/
├── unity/                  Unity project
│   └── Assets/Scripts/     Core (game rules), View, Input, Net (WebSocket server)
├── agent/
│   ├── grid_agent/         WebSocket client, tools, prompts, runner, level loader, path-finding
│   ├── scripts/            run_agent, run_experiment, analyze, plot_paths, check_suite, pick_levels
│   ├── levels/             The six level files
│   ├── experiments/        Experiment configs (JSON)
│   └── results/            Results, summary tables, figures
└── docs/
```

## Design notes

- **Rules are separate from display and networking.** The game logic is a plain C# class, so keyboard input and the WebSocket server use exactly the same rules.
- **Text instead of screenshots.** An ASCII map with coordinates is cheap and exact, and it makes it clear whether a failure comes from planning or from perception.
- **Direct agent loop, no MCP.** Owning the loop makes batch runs, token counting and resuming easy. An MCP server could sit on top of the same WebSocket interface.
- **Budgets relative to the shortest path.** Every level gets `ceil(shortest path × factor)` steps, so difficulty is comparable across maps. The best coin count within a budget is computed exactly and cross-checked against a second algorithm.
- **Levels are frozen.** About half of the randomly generated maps had no path to the exit, so a script filters them with a BFS and the chosen maps are saved as text files. Results never depend on the map generator.

## Roadmap

- [ ] More models: Claude Sonnet, then other providers through an OpenAI-compatible adapter
- [ ] Ablations: strategy hint on or off, step budget ×1.2 and ×3.0, `explored` versus `visible_only`
- [ ] A short recording of an agent playing a level

---

Built by leowulab · [GitHub](https://github.com/<your-username>) · [LinkedIn](https://www.linkedin.com/in/<your-profile>)
