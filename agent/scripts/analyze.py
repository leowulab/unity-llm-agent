import argparse
import math
from pathlib import Path

import pandas as pd


def wilson(k: int, n: int, z: float = 1.96):
    """95% Wilson confidence interval for the win rate. More reliable than the raw proportion for small samples."""
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - m) / d, (c + m) / d


def summarize(df: pd.DataFrame, by) -> pd.DataFrame:
    out = df.groupby(by).agg(
        n=("win", "size"), wins=("win", "sum"), score=("score", "mean"), eff=("eff", "mean"),
        text=("text_rate", "mean"), bumps=("wall_bumps", "mean"), revisits=("revisits", "mean"),
        turns=("turns", "mean"), tokens_in=("input_tokens", "mean"),
    )
    out["win_rate"] = out["wins"] / out["n"]
    out["ci95"] = [f"{max(0.0, lo):.2f}-{min(1.0, hi):.2f}"
               for lo, hi in (wilson(int(w), int(n)) for w, n in zip(out["wins"], out["n"]))]
    out["tokens_in"] = (out["tokens_in"] / 1000).round(1)
    cols = ["n", "win_rate", "ci95", "score", "eff", "text", "bumps", "revisits", "turns", "tokens_in"]
    return out[cols].round(3)


def to_md(df: pd.DataFrame) -> str:
    df = df.reset_index()
    head = "| " + " | ".join(map(str, df.columns)) + " |"
    sep = "|" + "---|" * len(df.columns)
    rows = ["| " + " | ".join(str(v).replace("|", "\\|") for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join([head, sep, *rows])


def plot_bar(piv: pd.DataFrame, title: str, ylabel: str, path: Path, ylim=None) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ax = piv.plot(kind="bar", figsize=(11, 5), ylim=ylim)
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.legend(fontsize=8)
    plt.xticks(rotation=30, ha="right")
    plt.tight_layout()
    plt.savefig(path, dpi=150)
    plt.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("results", help="results/<name>.jsonl")
    ap.add_argument("--no-figs", action="store_true")
    args = ap.parse_args()

    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 30)

    path = Path(args.results)
    df = pd.read_json(path, lines=True)

    df["win"] = df["status"] == "won"
    best = df["best_coins"].where(df["best_coins"] > 0)
    ratio = (df["coins"] / best).fillna(1.0)                 # Levels with 0 optimal coins: a win is a perfect score
    df["score"] = ratio.where(df["win"], 0.0)                # A non-win scores 0
    df["eff"] = (df["optimal_steps"] / df["steps_used"]).where(df["win"])   # Counted only for won runs
    df["text_rate"] = (df["text_turns"] / df["turns"]).where(df["model"] != "random")
    df["cond"] = (df["model"] + " / " + df["mode"] + " / x" + df["factor"].astype(str) + " / "
              + df["hint"].map({True: "hint", False: "nohint"}))

    over = df[df["win"] & (df["coins"] > df["best_coins"])]
    if len(over):
        print(f"WARNING: {len(over)} wins collected more coins than best_coins; the bound may be wrong.\n")

    print(f"{path.name}: {len(df)} episodes\n")
    print("== overall by condition ==")
    overall = summarize(df, "cond")
    print(overall.to_string(), "\n")

    print("== win rate by level ==")
    piv_win = df.pivot_table(index="level", columns="cond", values="win", aggfunc="mean").round(2)
    print(piv_win.to_string(), "\n")

    print("== score by level (win × coins / best_coins) ==")
    piv_score = df.pivot_table(index="level", columns="cond", values="score", aggfunc="mean").round(2)
    print(piv_score.to_string(), "\n")

    print("== how episodes ended ==")
    print(df.groupby("cond")["status"].value_counts().unstack(fill_value=0).to_string(), "\n")

    stem = path.stem
    out_md = path.with_name(f"{stem}_summary.md")
    out_md.write_text(
        "## Overall\n\n" + to_md(overall)
        + "\n\n## Win rate by level\n\n" + to_md(piv_win)
        + "\n\n## Score by level\n\n" + to_md(piv_score) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {out_md}")

    if not args.no_figs:
        figs = path.parent / "figs"
        figs.mkdir(exist_ok=True)
        plot_bar(piv_win, "Win rate by level", "win rate", figs / f"{stem}_win_rate.png", ylim=(0, 1.05))
        plot_bar(df.pivot_table(index="level", columns="cond", values="eff", aggfunc="mean"),
                 "Step efficiency in won episodes (optimal / used)", "efficiency", figs / f"{stem}_efficiency.png", ylim=(0, 1.05))
        plot_bar(df.groupby("cond")["input_tokens"].mean().div(1000).to_frame("input tokens (k)"),
                 "Average input tokens per episode", "k tokens", figs / f"{stem}_tokens.png")
        print(f"wrote figures to {figs}")


if __name__ == "__main__":
    main()