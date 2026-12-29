from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from src.calendars import (
    is_business_day,
    settlement_date,
)

from src.trades import (
    TradeConfig,
    generate_trades,
)

from src.settlement import (
    SettlementConfig,
    daily_capacity,
)

from src.interventions import (
    INTERVENTION_COSTS,
    plan_cost,
    simulate_plan,
)

from experiments.optimize import (
    candidate_plans,
    select_plan,
)


RESULTS = (
    Path(__file__).resolve().parents[1]
    / "results"
)


@pytest.fixture(scope="module")
def trades():

    return generate_trades(
        TradeConfig(seed=42)
    )


@pytest.fixture(scope="module")
def baseline(trades):

    return simulate_plan(
        trades,
        options=(),
        regime="migration",
    )


@pytest.fixture(scope="module")
def optimized(trades):

    return simulate_plan(
        trades,
        options=(
            "surge_capacity",
            "treasury_staff",
        ),
        regime="migration",
    )


@pytest.fixture(scope="module")
def prefunded(trades):

    return simulate_plan(
        trades,
        options=("prefunding",),
        regime="migration",
    )


# ==========================================
# CALENDAR TESTS
# ==========================================

def test_t2_settlement_date():

    assert settlement_date(
        date(2027, 10, 8),
        "UK",
        "t2",
    ) == date(2027, 10, 12)


def test_t1_settlement_date():

    assert settlement_date(
        date(2027, 10, 11),
        "EU",
        "t1",
    ) == date(2027, 10, 12)


def test_double_settlement_day():

    friday_trade = settlement_date(
        date(2027, 10, 8),
        "UK",
        "migration",
    )

    monday_trade = settlement_date(
        date(2027, 10, 11),
        "UK",
        "migration",
    )

    assert friday_trade == monday_trade
    assert friday_trade == date(2027, 10, 12)


def test_us_holiday():

    holiday = date(2027, 10, 11)

    assert not is_business_day(
        holiday,
        "USD",
    )

    assert is_business_day(
        holiday,
        "UK",
    )


# ==========================================
# TRADE GENERATION TESTS
# ==========================================

def test_trade_reproducibility(trades):

    repeated = generate_trades(
        TradeConfig(seed=42)
    )

    assert trades == repeated


def test_trade_integrity(trades):

    ids = [
        trade.trade_id
        for trade in trades
    ]

    assert len(ids) == len(set(ids))

    assert all(
        trade.notional_usd > 0
        for trade in trades
    )

    assert all(
        trade.notional_local > 0
        for trade in trades
    )

    assert all(
        trade.executed_at.tzinfo is not None
        for trade in trades
    )


# ==========================================
# SETTLEMENT TESTS
# ==========================================

def test_required_settlement_dates(baseline):

    outcomes, _ = baseline

    for outcome in outcomes:

        trade = outcome.flow.trade

        expected = settlement_date(
            trade.trade_date,
            trade.market,
            "migration",
        )

        assert outcome.flow.due_date == expected


def test_no_early_settlement(baseline):

    outcomes, _ = baseline

    for outcome in outcomes:

        if outcome.settled_date is not None:

            assert (
                outcome.settled_date
                >= outcome.flow.due_date
            )


def test_baseline_capacity_limits(baseline):

    outcomes, _ = baseline

    config = SettlementConfig()

    counts = Counter(

        (
            outcome.flow.trade.market,
            outcome.settled_date,
        )

        for outcome in outcomes

        if outcome.settled_date is not None

    )

    for (market, day), count in counts.items():

        assert count <= daily_capacity(
            market,
            day,
            config,
        )


def test_surge_capacity_limits(optimized):

    outcomes, _ = optimized

    config = SettlementConfig(
        surge_uk_capacity=110,
        surge_eu_capacity=90,
    )

    counts = Counter(

        (
            outcome.flow.trade.market,
            outcome.settled_date,
        )

        for outcome in outcomes

        if outcome.settled_date is not None

    )

    for (market, day), count in counts.items():

        assert count <= daily_capacity(
            market,
            day,
            config,
        )


def test_surge_is_temporary():

    config = SettlementConfig(
        surge_uk_capacity=110,
        surge_eu_capacity=90,
    )

    assert daily_capacity(
        "UK",
        date(2027, 10, 12),
        config,
    ) == 255

    assert daily_capacity(
        "UK",
        date(2027, 10, 13),
        config,
    ) == 145

    assert daily_capacity(
        "EU",
        date(2027, 10, 12),
        config,
    ) == 210


def test_failure_accounting(baseline):

    outcomes, metrics = baseline

    assert (
        metrics["on_time"]
        + metrics["failed"]
        == metrics["total_trades"]
    )

    assert len(outcomes) == metrics["total_trades"]

    assert (
        sum(metrics["failure_causes"].values())
        == metrics["failed"]
    )


def test_delay_cost_calculation(baseline):

    outcomes, _ = baseline

    config = SettlementConfig()

    for outcome in outcomes:

        if outcome.on_time:

            assert outcome.delay_cost == 0

        elif outcome.settled_date is not None:

            notional = (
                outcome.flow.trade.notional_usd
            )

            expected_cost = (
                config.fixed_failure_cost
                +
                notional
                * config.annual_delay_rate
                * outcome.delay_calendar_days
                / 365
            )

            assert outcome.delay_cost == pytest.approx(
                expected_cost,
                abs=0.01,
            )


# ==========================================
# INTERVENTION TESTS
# ==========================================

def test_prefunding_constraints(prefunded):

    outcomes, metrics = prefunded

    funded_trades = [

        outcome.flow.trade

        for outcome in outcomes

        if outcome.flow.prefunded

    ]

    assert (
        len(funded_trades)
        == metrics["prefunded_trades"]
    )

    assert metrics["prefunded_value"] <= 12_000_000.01

    for trade in funded_trades:

        assert trade.requires_usd_funding

        assert trade.trade_date in [
            date(2027, 10, 8),
            date(2027, 10, 11),
        ]

    gbp_funding = sum(

        trade.notional_usd

        for trade in funded_trades

        if trade.currency == "GBP"

    )

    eur_funding = sum(

        trade.notional_usd

        for trade in funded_trades

        if trade.currency == "EUR"

    )

    assert gbp_funding <= 6_600_000.01

    assert eur_funding <= 5_400_000.01


def test_intervention_costs():

    assert plan_cost(()) == 0

    assert plan_cost(
        (
            "surge_capacity",
            "treasury_staff",
        )
    ) == 21000

    assert plan_cost(
        tuple(INTERVENTION_COSTS)
    ) == pytest.approx(
        49890.41,
        abs=0.01,
    )


def test_total_cost_accounting(optimized):

    outcomes, metrics = optimized

    assert sum(
        outcome.delay_cost
        for outcome in outcomes
    ) == pytest.approx(
        metrics["total_delay_cost"],
        abs=0.01,
    )

    assert (
        metrics["total_delay_cost"]
        + metrics["intervention_cost"]
    ) == pytest.approx(
        metrics["total_modeled_cost"],
        abs=0.01,
    )


# ==========================================
# OPTIMIZATION TESTS
# ==========================================

def test_all_candidate_plans():

    plans = candidate_plans()

    assert len(plans) == 32

    assert len(set(plans)) == 32

    assert () in plans

    assert tuple(
        sorted(INTERVENTION_COSTS)
    ) in plans


def test_budget_compliance():

    summary = pd.read_csv(
        RESULTS / "plan_summary.csv"
    )

    for budget in [
        0,
        10000,
        15000,
        20000,
        25000,
        50000,
    ]:

        for objective in [
            "cost",
            "reliability",
        ]:

            selected = select_plan(
                summary,
                budget,
                objective,
            )

            assert (
                selected["intervention_cost"]
                <= budget
            )


# ==========================================
# REGRESSION TESTS
# ==========================================

def test_baseline_regression(baseline):

    _, metrics = baseline

    assert metrics["total_trades"] == 3370

    assert metrics["failed"] == 553

    assert metrics["transition_due"] == 463

    assert metrics["transition_failed"] == 198

    assert metrics["total_modeled_cost"] == pytest.approx(
        72439.93,
        abs=0.01,
    )


def test_optimized_regression(optimized):

    _, metrics = optimized

    assert metrics["failed"] == 137

    assert metrics["intervention_cost"] == 21000

    reliability = (
        100 * metrics["on_time"]
        / metrics["total_trades"]
    )

    assert reliability == pytest.approx(
        95.93,
        abs=0.01,
    )


# ==========================================
# EXPERIMENT INTEGRITY TESTS
# ==========================================

def test_planning_holdout_separation():

    planning = pd.read_csv(
        RESULTS / "planning_runs.csv"
    )

    holdout = pd.read_csv(
        RESULTS / "holdout_runs.csv"
    )

    assert len(planning) == 384

    assert len(holdout) == 1152

    assert set(
        planning["seed"]
    ).isdisjoint(
        set(holdout["seed"])
    )


def test_holdout_experiment_design():

    holdout = pd.read_csv(
        RESULTS / "holdout_runs.csv"
    )

    assert holdout["scenario"].nunique() == 8

    assert holdout["policy"].nunique() == 6

    counts = holdout.groupby(
        ["scenario", "policy"]
    ).size()

    assert (counts == 24).all()

    assert not holdout.duplicated(
        subset=[
            "scenario",
            "policy",
            "seed",
        ]
    ).any()


def test_holdout_savings():

    holdout = pd.read_csv(
        RESULTS / "holdout_runs.csv"
    )

    normal = holdout[
        holdout["scenario"] == "normal"
    ]

    paired = normal.pivot(
        index="seed",
        columns="policy",
        values="total_cost",
    )

    savings = (
        paired["baseline"]
        - paired["optimized"]
    )

    assert (savings > 0).all()

    assert savings.mean() == pytest.approx(
        49640.15,
        abs=0.02,
    )