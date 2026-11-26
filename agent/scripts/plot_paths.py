import argparse
import json
from math import ceil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from grid_agent.levels import load_levels


def draw_level(ax, lv) -> None:
    for (x, y), ch in lv.cells().items():
        if ch == "#":
            ax.add_patch(Rectangle((x - .5, y - .5), 1, 1, color="#333333"))
        elif ch == "E":
            ax.add_patch(Rectangle((x - .5, y - .5), 1, 1, color="#44bb44"))
        elif ch == "S":
            ax.add_patch(Rectangle((x - .5, y - .5), 1, 1, color="#88ccff"))
        elif ch == "C":
            ax.plot(x, y, "o", color="gold", markeredgecolor="#aa8800", markersize=10, zorder=3)
    ax.set_xlim(-.5, 9.5)
    ax.set_ylim(-.5, 9.5)
    ax.set_aspect("equal")
    ax.set_xticks(range(10))
    ax.set_yticks(range(10))
    ax.grid(alpha=.15)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--model", help="Default_non-random_model")
    ap.add_argument("--mode", default="visible_only")
    ap.add_argument("--factor", type=float, default=1.5)
    ap.add_argument("--level", help="Plot_single_level")
    args = ap.parse_args()

    path = Path(args.results)
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    model = args.model or next((r["model"] for r in rows if r["model"] != "random"), None)
    rows = [r for r in rows if r["model"] == model and r["mode"] == args.mode and r["factor"] == args.factor]
    if not rows or not any(r.get("path") for r in rows):
        raise SystemExit("No matching episodes with a 'path' field (results recorded before the path change have none).")

    levels = [lv for lv in load_levels() if args.level in (None, lv.id)]
    cols = min(3, len(levels))
    nrows = ceil(len(levels) / cols)
    fig, axes = plt.subplots(nrows, cols, figsize=(5.2 * cols, 5.4 * nrows), squeeze=False)

    for ax, lv in zip(axes.flat, levels):
        draw_level(ax, lv)
        trials = sorted((r for r in rows if r["level"] == lv.id), key=lambda r: r["trial"])
        wins = sum(r["status"] == "won" for r in trials)
        for i, r in enumerate(trials):
            pts = r.get("path") or []
            if len(pts) < 2:
                continue
            off = (i - (len(trials) - 1) / 2) * 0.07          # Offset overlapping paths slightly
            xs, ys = [p[0] + off for p in pts], [p[1] + off for p in pts]
            won = r["status"] == "won"
            color = "#1a7f37" if won else "#d1242f"
            ax.plot(xs, ys, "-" if won else "--", color=color, lw=1.8, alpha=.75, zorder=4)
            ax.plot(xs[-1], ys[-1], "*" if won else "X", color=color, markersize=9, zorder=5)
        ax.set_title(f"{lv.id}   won {wins}/{len(trials)}   (opt {lv.optimal_steps}, budget {lv.max_steps(args.factor)})",
                     fontsize=10)
    for ax in list(axes.flat)[len(levels):]:
        ax.axis("off")

    out = path.parent / "figs"
    out.mkdir(exist_ok=True)
    target = out / f"{path.stem}_paths_{model}.png"
    fig.suptitle(f"{model} / {args.mode} / x{args.factor}   (green solid = win, red dashed = loss)")
    plt.tight_layout()
    plt.savefig(target, dpi=140)
    print(f"wrote {target}")


if __name__ == "__main__":
    main()