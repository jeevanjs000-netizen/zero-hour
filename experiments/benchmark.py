from pathlib import Path
from dataclasses import replace

import numpy as np
import pandas as pd
from scipy.stats import t

from src.trades import TradeConfig, generate_trades
from src.lifecycle import LifecycleConfig
from src.settlement import SettlementConfig
from src.interventions import (
    INTERVENTION_COSTS,
    simulate_plan,
)

from experiments.optimize import (
    select_plan,
    decode_plan,
)


RESULTS = Path("results")

HOLDOUT_SEEDS = range(1000, 1024)

BUDGET = 25000

SERVICE_TARGET = 95.0


SCENARIOS = {

    "normal": (
        {},
        {},
        {},
    ),

    "high_volume": (
        {"mean_trades_per_day": 275},
        {},
        {},
    ),

    "funding_heavy": (
        {"usd_funding_probability": 0.50},
        {},
        {},
    ),

    "matching_exceptions": (
        {"exception_probability": 0.24},
        {},
        {},
    ),

    "treasury_disruption": (
        {},
        {"funding_workers": 3},
        {},
    ),

    "late_execution": (
        {"late_trade_probability": 0.60},
        {},
        {},
    ),

    "capacity_disruption": (
        {},
        {},
        {
            "uk_daily_capacity": 125,
            "eu_daily_capacity": 105,
        },
    ),

    "compound_stress": (
        {
            "mean_trades_per_day": 260,
            "usd_funding_probability": 0.50,
            "exception_probability": 0.20,
            "late_trade_probability": 0.55,
        },
        {"funding_workers": 3},
        {
            "uk_daily_capacity": 130,
            "eu_daily_capacity": 108,
        },
    ),

}


def load_plans():

    summary = pd.read_csv(
        RESULTS / "plan_summary.csv"
    )

    recommended = select_plan(
        summary,
        BUDGET,
        objective="cost",
    )

    stretch_candidates = summary[
        summary["mean_on_time_pct"] >= 97
    ].sort_values(
        ["intervention_cost", "mean_total_cost", "plan"]
    )

    if stretch_candidates.empty:

        stretch = summary.sort_values(
            "mean_on_time_pct",
            ascending=False,
        ).iloc[0]

    else:

        stretch = stretch_candidates.iloc[0]

    return {

        "baseline": (),

        "treasury_only": (
            "treasury_staff",
        ),

        "surge_only": (
            "surge_capacity",
        ),

        "optimized": decode_plan(
            recommended["plan"]
        ),

        "stretch": decode_plan(
            stretch["plan"]
        ),

        "all_interventions": tuple(
            sorted(INTERVENTION_COSTS)
        ),

    }


def confidence_interval(values):

    values = np.asarray(
        values,
        dtype=float,
    )

    mean = values.mean()

    if len(values) < 2:
        return mean, mean

    standard_error = (
        values.std(ddof=1)
        / np.sqrt(len(values))
    )

    margin = (
        t.ppf(0.975, len(values) - 1)
        * standard_error
    )

    return mean - margin, mean + margin


def evaluate_scenarios(plans):

    records = []

    for scenario, overrides in SCENARIOS.items():

        trade_changes, lifecycle_changes, settlement_changes = overrides

        print(f"\nRUNNING: {scenario}")

        lifecycle_config = replace(
            LifecycleConfig(),
            **lifecycle_changes,
        )

        settlement_config = replace(
            SettlementConfig(),
            **settlement_changes,
        )

        for index, seed in enumerate(
            HOLDOUT_SEEDS,
            start=1,
        ):

            trade_config = replace(
                TradeConfig(seed=seed),
                **trade_changes,
            )

            trades = generate_trades(
                trade_config
            )

            for name, options in plans.items():

                _, metrics = simulate_plan(
                    trades,
                    options=options,
                    regime="migration",
                    lifecycle_config=lifecycle_config,
                    settlement_config=settlement_config,
                )

                on_time_pct = (
                    100 * metrics["on_time"]
                    / metrics["total_trades"]
                )

                records.append({

                    "scenario": scenario,

                    "seed": seed,

                    "policy": name,

                    "total_trades": metrics["total_trades"],

                    "failed": metrics["failed"],

                    "on_time_pct": on_time_pct,

                    "target_met": (
                        on_time_pct >= SERVICE_TARGET
                    ),

                    "unsettled": metrics["unsettled"],

                    "transition_failed": (
                        metrics["transition_failed"]
                    ),

                    "delay_cost": (
                        metrics["total_delay_cost"]
                    ),

                    "intervention_cost": (
                        metrics["intervention_cost"]
                    ),

                    "total_cost": (
                        metrics["total_modeled_cost"]
                    ),

                    "delayed_notional": (
                        metrics["failed_notional_usd"]
                    ),

                })

            if index % 6 == 0:

                print(
                    f"Completed {index}/"
                    f"{len(HOLDOUT_SEEDS)} markets"
                )

    return pd.DataFrame(records)


def summarize(runs):

    summary = (

        runs.groupby(
            ["scenario", "policy"],
            as_index=False,
        )

        .agg(

            mean_on_time_pct=(
                "on_time_pct", "mean"
            ),

            worst_on_time_pct=(
                "on_time_pct", "min"
            ),

            mean_failures=(
                "failed", "mean"
            ),

            mean_total_cost=(
                "total_cost", "mean"
            ),

            p95_total_cost=(
                "total_cost",
                lambda x: x.quantile(0.95),
            ),

            mean_transition_failures=(
                "transition_failed", "mean"
            ),

            mean_unsettled=(
                "unsettled", "mean"
            ),

            target_success_rate=(
                "target_met", "mean"
            ),

        )

    )

    summary["target_success_rate"] *= 100

    return summary


def paired_comparisons(runs):

    records = []

    comparisons = [

        ("optimized", "baseline"),

        ("optimized", "treasury_only"),

        ("optimized", "surge_only"),

        ("optimized", "all_interventions"),

        ("stretch", "optimized"),

    ]

    for scenario in SCENARIOS:

        subset = runs[
            runs["scenario"] == scenario
        ]

        for candidate, baseline in comparisons:

            left = subset[
                subset["policy"] == candidate
            ]

            right = subset[
                subset["policy"] == baseline
            ]

            paired = left.merge(
                right,
                on="seed",
                suffixes=("_candidate", "_baseline"),
                validate="one_to_one",
            )

            savings = (
                paired["total_cost_baseline"]
                - paired["total_cost_candidate"]
            )

            failures_avoided = (
                paired["failed_baseline"]
                - paired["failed_candidate"]
            )

            reliability_gain = (
                paired["on_time_pct_candidate"]
                - paired["on_time_pct_baseline"]
            )

            low, high = confidence_interval(
                savings
            )

            records.append({

                "scenario": scenario,

                "candidate": candidate,

                "baseline": baseline,

                "mean_net_savings": savings.mean(),

                "ci_low": low,

                "ci_high": high,

                "positive_savings_rate": (
                    100 * (savings > 0).mean()
                ),

                "mean_failures_avoided": (
                    failures_avoided.mean()
                ),

                "reliability_gain_pp": (
                    reliability_gain.mean()
                ),

            })

    return pd.DataFrame(records)


def main():

    RESULTS.mkdir(exist_ok=True)

    plans = load_plans()

    print("ZERO HOUR - OUT-OF-SAMPLE EVALUATION")
    print("=" * 75)

    print("\nFIXED INTERVENTION PLANS")

    for name, options in plans.items():

        print(
            f"{name:20s}: "
            f"{' + '.join(options) or 'none'}"
        )

    runs = evaluate_scenarios(plans)

    summary = summarize(runs)

    comparisons = paired_comparisons(runs)

    runs.to_csv(
        RESULTS / "holdout_runs.csv",
        index=False,
    )

    summary.to_csv(
        RESULTS / "holdout_summary.csv",
        index=False,
    )

    comparisons.to_csv(
        RESULTS / "holdout_comparisons.csv",
        index=False,
    )

    pd.set_option("display.width", 240)

    print("\nNORMAL MARKET PERFORMANCE")
    print("=" * 75)

    normal = summary[
        summary["scenario"] == "normal"
    ]

    print(

        normal[[

            "policy",

            "mean_on_time_pct",

            "mean_failures",

            "mean_total_cost",

            "p95_total_cost",

            "target_success_rate",

        ]]

        .round(2)
        .to_string(index=False)

    )

    print("\nOPTIMIZED PLAN UNDER STRESS")
    print("=" * 75)

    optimized = summary[
        summary["policy"] == "optimized"
    ]

    print(

        optimized[[

            "scenario",

            "mean_on_time_pct",

            "worst_on_time_pct",

            "mean_failures",

            "mean_total_cost",

            "target_success_rate",

            "mean_unsettled",

        ]]

        .round(2)
        .to_string(index=False)

    )

    print("\nOPTIMIZED VS BASELINE")
    print("=" * 75)

    selected = comparisons[

        (comparisons["candidate"] == "optimized")

        &

        (comparisons["baseline"] == "baseline")

    ]

    print(

        selected[[

            "scenario",

            "mean_net_savings",

            "ci_low",

            "ci_high",

            "positive_savings_rate",

            "mean_failures_avoided",

            "reliability_gain_pp",

        ]]

        .round(2)
        .to_string(index=False)

    )

    print("\nNORMAL MARKET - ALTERNATIVE PLANS")
    print("=" * 75)

    print(

        comparisons[
            comparisons["scenario"] == "normal"
        ]

        .round(2)
        .to_string(index=False)

    )

    print("\nAll holdout benchmark results saved.")


if __name__ == "__main__":
    main()