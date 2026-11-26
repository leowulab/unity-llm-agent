from grid_agent.levels import load_levels
from grid_agent.oracle import best_coins

FACTORS = [1.0, 1.2, 1.5, 2.0, 3.0]


def main() -> None:
    print(f"{'level':<14}{'opt':>4}{'coins':>6}" + "".join(f"{'x' + str(f):>11}" for f in FACTORS))
    print(" " * 24 + "".join(f"{'steps/best':>11}" for _ in FACTORS))
    for lv in load_levels():
        cells = []
        for f in FACTORS:
            budget = lv.max_steps(f)
            cells.append(f"{budget}/{best_coins(lv.cells(), lv.start, lv.exit, budget)}")
        print(f"{lv.id:<14}{lv.optimal_steps:>4}{lv.total_coins:>6}" + "".join(f"{c:>11}" for c in cells))


if __name__ == "__main__":
    main()