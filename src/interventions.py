from dataclasses import replace
from datetime import date

from src.trades import (
    TradeConfig,
    generate_trades,
)

from src.lifecycle import (
    LifecycleConfig,
    run_lifecycle,
)

from src.settlement import (
    SettlementConfig,
    run_settlement,
    evaluate_settlement,
)


PREFUND_AMOUNT = 12_000_000

PREFUND_RATE = 0.06

PREFUND_DAYS = 4

PREFUND_SETUP_COST = 1500.0


PREFUND_COST = (
    PREFUND_SETUP_COST

    + PREFUND_AMOUNT
    * PREFUND_RATE
    * PREFUND_DAYS / 365
)


INTERVENTION_COSTS = {
    "automation": 12_000.0,

    "extended_coverage": 7_500.0,

    "treasury_staff": 9_000.0,

    "prefunding": PREFUND_COST,

    "surge_capacity": 12_000.0,
}


def plan_cost(options):

    options = set(options)

    unknown = (
        options
        - set(INTERVENTION_COSTS)
    )

    if unknown:

        raise ValueError(
            f"Unknown interventions: {unknown}"
        )

    return sum(
        INTERVENTION_COSTS[option]
        for option in options
    )


def select_prefunded_trades(trades):

    # Separate currency balances expressed
    # in USD-equivalent monetary units.

    balances = {
        "GBP": PREFUND_AMOUNT * 0.55,

        "EUR": PREFUND_AMOUNT * 0.45,
    }

    eligible_dates = {
        date(2027, 10, 8),

        date(2027, 10, 11),
    }

    selected = set()

    total_reserved = 0.0

    ordered = sorted(
        trades,
        key=lambda t: (
            t.executed_at,
            t.trade_id,
        ),
    )

    for trade in ordered:

        if not trade.requires_usd_funding:

            continue

        if trade.trade_date not in eligible_dates:

            continue

        amount = trade.notional_usd

        currency = trade.currency

        if balances[currency] >= amount:

            balances[currency] -= amount

            selected.add(
                trade.trade_id
            )

            total_reserved += amount

    return selected, total_reserved


def build_plan(
    options,
    lifecycle_config=None,
    settlement_config=None,
):

    options = set(options)

    cost = plan_cost(options)

    if lifecycle_config is None:

        lifecycle_config = LifecycleConfig()

    if settlement_config is None:

        settlement_config = SettlementConfig()

    if "automation" in options:

        lifecycle_config = replace(
            lifecycle_config,

            matching_multiplier=(
                lifecycle_config.matching_multiplier
                * 0.50
            ),

            exception_multiplier=(
                lifecycle_config.exception_multiplier
                * 0.65
            ),

            instruction_multiplier=(
                lifecycle_config.instruction_multiplier
                * 0.50
            ),
        )

    if "extended_coverage" in options:

        lifecycle_config = replace(
            lifecycle_config,

            ops_open_hour=min(
                lifecycle_config.ops_open_hour,
                6,
            ),

            ops_close_hour=max(
                lifecycle_config.ops_close_hour,
                22,
            ),
        )

    if "treasury_staff" in options:

        lifecycle_config = replace(
            lifecycle_config,

            funding_workers=(
                lifecycle_config.funding_workers + 2
            ),
        )

    if "surge_capacity" in options:

        settlement_config = replace(
            settlement_config,

            surge_uk_capacity=(
                settlement_config.surge_uk_capacity
                + 110
            ),

            surge_eu_capacity=(
                settlement_config.surge_eu_capacity
                + 90
            ),
        )

    return (
        lifecycle_config,
        settlement_config,
        cost,
    )


def simulate_plan(
    trades,
    options=(),
    regime="migration",
    lifecycle_config=None,
    settlement_config=None,
):

    options = set(options)

    (
        lifecycle_config,

        settlement_config,

        intervention_cost,

    ) = build_plan(
        options,
        lifecycle_config,
        settlement_config,
    )

    prefunded_ids = set()

    prefunded_value = 0.0

    if "prefunding" in options:

        (
            prefunded_ids,
            prefunded_value,
        ) = select_prefunded_trades(
            trades
        )

    flows = run_lifecycle(
        trades,

        regime=regime,

        config=lifecycle_config,

        prefunded_trade_ids=prefunded_ids,
    )

    outcomes = run_settlement(
        flows,

        config=settlement_config,
    )

    metrics = evaluate_settlement(
        outcomes
    )

    metrics["plan"] = (
        " + ".join(
            sorted(options)
        )

        if options else "baseline"
    )

    metrics["intervention_cost"] = (
        intervention_cost
    )

    metrics["total_modeled_cost"] = (
        metrics["total_delay_cost"]
        + intervention_cost
    )

    metrics["prefunded_trades"] = (
        len(prefunded_ids)
    )

    metrics["prefunded_value"] = (
        prefunded_value
    )

    return outcomes, metrics


def run_comparison():

    trades = generate_trades(
        TradeConfig()
    )

    _, baseline = simulate_plan(
        trades
    )

    plans = [
        (),
    ]

    for option in INTERVENTION_COSTS:

        plans.append(
            (option,)
        )

    plans.append(
        tuple(INTERVENTION_COSTS)
    )

    print("ZERO HOUR - INTERVENTION ANALYSIS")
    print("=" * 70)

    for options in plans:

        _, metrics = simulate_plan(
            trades,
            options,
        )

        savings = (
            baseline["total_delay_cost"]

            - metrics["total_delay_cost"]
        )

        net_savings = (
            baseline["total_modeled_cost"]

            - metrics["total_modeled_cost"]
        )

        avoided = (
            baseline["failed"]
            - metrics["failed"]
        )

        print(
            f"\n--- {metrics['plan'].upper()} ---"
        )

        print(
            f"On-time rate: "
            f"{metrics['on_time_rate']:.2%}"
        )

        print(
            f"Failures: "
            f"{metrics['failed']}"
        )

        print(
            f"Failures avoided: {avoided}"
        )

        print(
            f"October 12 failures: "
            f"{metrics['transition_failed']}"
        )

        print(
            f"Remaining delay cost: "
            f"${metrics['total_delay_cost']:,.2f}"
        )

        print(
            f"Intervention cost: "
            f"${metrics['intervention_cost']:,.2f}"
        )

        print(
            f"Total modeled cost: "
            f"${metrics['total_modeled_cost']:,.2f}"
        )

        print(
            f"Gross delay-cost savings: "
            f"${savings:,.2f}"
        )

        print(
            f"Net savings: "
            f"${net_savings:,.2f}"
        )

        print(
            f"Prefunded trades: "
            f"{metrics['prefunded_trades']}"
        )


if __name__ == "__main__":

    run_comparison()