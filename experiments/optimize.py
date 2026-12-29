from itertools import combinations
from pathlib import Path

import pandas as pd

from src.trades import TradeConfig, generate_trades
from src.interventions import (
    INTERVENTION_COSTS,
    plan_cost,
    simulate_plan,
)


RESULTS = Path("results")

PLANNING_SEEDS = range(100, 112)

BUDGETS = [
    0,
    10000,
    15000,
    20000,
    25000,
    30000,
    40000,
    50000,
]

RELIABILITY_TARGETS = [
    90,
    92,
    94,
    95,
    96,
    97,
    98,
]


def candidate_plans():

    options = sorted(INTERVENTION_COSTS)

    return [
        combo
        for size in range(len(options) + 1)
        for combo in combinations(options, size)
    ]


def plan_name(options):

    return " + ".join(sorted(options)) or "baseline"


def decode_plan(name):

    if name == "baseline":
        return ()

    return tuple(name.split(" + "))


def evaluate_plans():

    plans = candidate_plans()
    records = []

    seeds = list(PLANNING_SEEDS)

    for index, seed in enumerate(seeds, start=1):

        trades = generate_trades(
            TradeConfig(seed=seed)
        )

        for options in plans:

            _, metrics = simulate_plan(
                trades,
                options=options,
                regime="migration",
            )

            records.append({
                "seed": seed,
                "plan": plan_name(options),
                "intervention_cost": plan_cost(options),
                "total_trades": metrics["total_trades"],
                "failed": metrics["failed"],
                "on_time_pct": (
                    100 * metrics["on_time"]
                    / metrics["total_trades"]
                ),
                "delay_cost": metrics["total_delay_cost"],
                "total_cost": metrics["total_modeled_cost"],
                "transition_failed": metrics["transition_failed"],
                "delayed_notional": metrics["failed_notional_usd"],
            })

        print(
            f"Evaluated market {index}/{len(seeds)} "
            f"({len(plans)} plans)"
        )

    return pd.DataFrame(records)


def summarize_plans(runs):

    summary = (
        runs.groupby("plan", as_index=False)
        .agg(
            intervention_cost=("intervention_cost", "first"),
            mean_failures=("failed", "mean"),
            mean_on_time_pct=("on_time_pct", "mean"),
            worst_on_time_pct=("on_time_pct", "min"),
            mean_delay_cost=("delay_cost", "mean"),
            mean_total_cost=("total_cost", "mean"),
            p90_total_cost=(
                "total_cost",
                lambda x: x.quantile(0.90)
            ),
            mean_transition_failures=(
                "transition_failed", "mean"
            ),
            mean_delayed_notional=(
                "delayed_notional", "mean"
            ),
        )
    )

    baseline = summary.loc[
        summary["plan"] == "baseline"
    ].iloc[0]

    summary["net_savings"] = (
        baseline["mean_total_cost"]
        - summary["mean_total_cost"]
    )

    summary["failures_avoided"] = (
        baseline["mean_failures"]
        - summary["mean_failures"]
    )

    return summary.sort_values(
        "mean_total_cost"
    ).reset_index(drop=True)


def select_plan(summary, budget, objective="cost"):

    feasible = summary[
        summary["intervention_cost"] <= budget
    ].copy()

    if feasible.empty:
        raise ValueError("No affordable plans.")

    if objective == "cost":

        ranking = feasible.sort_values(
            [
                "mean_total_cost",
                "mean_failures",
                "intervention_cost",
                "plan",
            ]
        )

    elif objective == "reliability":

        ranking = feasible.sort_values(
            [
                "mean_on_time_pct",
                "mean_total_cost",
                "intervention_cost",
                "plan",
            ],
            ascending=[False, True, True, True],
        )

    else:
        raise ValueError("Unknown objective.")

    return ranking.iloc[0]


def budget_frontier(summary):

    records = []

    for budget in BUDGETS:

        for objective in ["cost", "reliability"]:

            best = select_plan(
                summary,
                budget,
                objective,
            )

            records.append({
                "budget": budget,
                "objective": objective,
                "plan": best["plan"],
                "actual_spend": best["intervention_cost"],
                "on_time_pct": best["mean_on_time_pct"],
                "mean_failures": best["mean_failures"],
                "total_cost": best["mean_total_cost"],
                "net_savings": best["net_savings"],
            })

    return pd.DataFrame(records)


def reliability_frontier(summary):

    records = []

    for target in RELIABILITY_TARGETS:

        feasible = summary[
            summary["mean_on_time_pct"] >= target
        ]

        if feasible.empty:

            records.append({
                "target": target,
                "feasible": False,
                "plan": "UNACHIEVABLE",
                "intervention_cost": None,
                "on_time_pct": None,
                "total_cost": None,
            })

            continue

        best = feasible.sort_values(
            [
                "intervention_cost",
                "mean_total_cost",
                "plan",
            ]
        ).iloc[0]

        records.append({
            "target": target,
            "feasible": True,
            "plan": best["plan"],
            "intervention_cost": best["intervention_cost"],
            "on_time_pct": best["mean_on_time_pct"],
            "total_cost": best["mean_total_cost"],
        })

    return pd.DataFrame(records)


def pareto_frontier(summary):

    efficient = []

    for _, candidate in summary.iterrows():

        dominated = (
            (
                summary["intervention_cost"]
                <= candidate["intervention_cost"]
            )
            &
            (
                summary["mean_on_time_pct"]
                >= candidate["mean_on_time_pct"]
            )
            &
            (
                (
                    summary["intervention_cost"]
                    < candidate["intervention_cost"]
                )
                |
                (
                    summary["mean_on_time_pct"]
                    > candidate["mean_on_time_pct"]
                )
            )
        ).any()

        if not dominated:
            efficient.append(candidate.to_dict())

    return pd.DataFrame(efficient).sort_values(
        "intervention_cost"
    )


def print_recommendation(summary, budget):

    print(f"\nMANAGEMENT DECISION: ${budget:,.0f} BUDGET")
    print("=" * 75)

    for objective in ["cost", "reliability"]:

        best = select_plan(
            summary,
            budget,
            objective,
        )

        print(f"\n--- {objective.upper()} FIRST ---")

        print(f"Recommended plan: {best['plan']}")
        print(
            f"Implementation cost: "
            f"${best['intervention_cost']:,.2f}"
        )
        print(
            f"Average on-time rate: "
            f"{best['mean_on_time_pct']:.2f}%"
        )
        print(
            f"Worst planning-market on-time rate: "
            f"{best['worst_on_time_pct']:.2f}%"
        )
        print(
            f"Average failures: "
            f"{best['mean_failures']:.2f}"
        )
        print(
            f"Expected modeled cost: "
            f"${best['mean_total_cost']:,.2f}"
        )
        print(
            f"Expected net savings: "
            f"${best['net_savings']:,.2f}"
        )


def main():

    RESULTS.mkdir(exist_ok=True)

    print("ZERO HOUR - INVESTMENT OPTIMIZATION")
    print("=" * 75)

    print(
        f"Candidate plans: "
        f"{len(candidate_plans())}"
    )

    print(
        f"Planning markets: "
        f"{len(PLANNING_SEEDS)}"
    )

    runs = evaluate_plans()

    summary = summarize_plans(runs)

    budgets = budget_frontier(summary)

    reliability = reliability_frontier(summary)

    pareto = pareto_frontier(summary)

    runs.to_csv(
        RESULTS / "planning_runs.csv",
        index=False,
    )

    summary.to_csv(
        RESULTS / "plan_summary.csv",
        index=False,
    )

    budgets.to_csv(
        RESULTS / "budget_frontier.csv",
        index=False,
    )

    reliability.to_csv(
        RESULTS / "reliability_frontier.csv",
        index=False,
    )

    pareto.to_csv(
        RESULTS / "pareto_frontier.csv",
        index=False,
    )

    pd.set_option("display.max_colwidth", 120)
    pd.set_option("display.width", 240)

    print("\nTOP 10 PLANS BY TOTAL COST")

    print(
        summary[[
            "plan",
            "intervention_cost",
            "mean_on_time_pct",
            "mean_failures",
            "mean_total_cost",
            "net_savings",
        ]]
        .head(10)
        .round(2)
        .to_string(index=False)
    )

    print_recommendation(summary, 25000)

    print("\nRELIABILITY TARGETS")

    print(
        reliability.round(2).to_string(index=False)
    )

    print("\nPARETO-EFFICIENT PLANS")

    print(
        pareto[[
            "plan",
            "intervention_cost",
            "mean_on_time_pct",
            "mean_total_cost",
            "net_savings",
        ]]
        .round(2)
        .to_string(index=False)
    )

    print("\nAll optimization results saved.")


if __name__ == "__main__":
    main()