from dataclasses import dataclass
from datetime import date, time
from collections import Counter, defaultdict

from src.calendars import (
    CALENDAR_START,
    CALENDAR_END,
    business_days,
    local_to_utc,
)

from src.trades import (
    TradeConfig,
    generate_trades,
)

from src.lifecycle import run_lifecycle


DOUBLE_SETTLEMENT_DATE = date(
    2027, 10, 12
)


@dataclass(frozen=True)
class SettlementConfig:

    uk_daily_capacity: int = 145

    eu_daily_capacity: int = 120

    surge_uk_capacity: int = 0

    surge_eu_capacity: int = 0

    fixed_failure_cost: float = 100.0

    annual_delay_rate: float = 0.06


@dataclass(frozen=True)
class SettlementOutcome:

    flow: object

    settled_date: object

    initial_blocker: str

    delay_calendar_days: int

    delay_cost: float

    @property
    def on_time(self):

        return (
            self.settled_date
            == self.flow.due_date
        )


def daily_capacity(
    market,
    day,
    config,
):

    if market == "UK":

        capacity = config.uk_daily_capacity

        if day == DOUBLE_SETTLEMENT_DATE:

            capacity += config.surge_uk_capacity

        return capacity

    if market == "EU":

        capacity = config.eu_daily_capacity

        if day == DOUBLE_SETTLEMENT_DATE:

            capacity += config.surge_eu_capacity

        return capacity

    raise ValueError(
        f"Unknown market: {market}"
    )


def stage_completed_by(stage, cutoff):

    return (
        stage is not None
        and stage.completed_at is not None
        and stage.completed_at <= cutoff
    )


def classify_blocker(flow, cutoff):

    if not stage_completed_by(
        flow.matching,
        cutoff,
    ):

        return "matching"

    instruction_ready = stage_completed_by(
        flow.instruction,
        cutoff,
    )

    funding_ready = (
        flow.funding_ready_at is not None
        and flow.funding_ready_at <= cutoff
    )

    if (
        not instruction_ready
        and not funding_ready
    ):

        return "instruction_and_funding"

    if not instruction_ready:

        return "instruction"

    if not funding_ready:

        return "funding"

    return "capacity"


def run_settlement(
    flows,
    config=None,
):

    if config is None:

        config = SettlementConfig()

    if min(
        config.uk_daily_capacity,
        config.eu_daily_capacity,
        config.surge_uk_capacity,
        config.surge_eu_capacity,
        config.fixed_failure_cost,
        config.annual_delay_rate,
    ) < 0:

        raise ValueError(
            "Negative settlement parameters"
        )

    settled_dates = {}

    initial_blockers = {}

    for market in ("UK", "EU"):

        due_by_day = defaultdict(list)

        for flow in flows:

            if flow.trade.market == market:

                due_by_day[
                    flow.due_date
                ].append(flow)

        pending = []

        days = business_days(
            CALENDAR_START,
            CALENDAR_END,
            market,
        )

        for day in days:

            newly_due = due_by_day.get(
                day,
                [],
            )

            pending.extend(newly_due)

            cutoff = local_to_utc(
                day,
                time(15, 0),
                market,
            )

            eligible = [
                flow
                for flow in pending

                if flow.ready_at is not None

                and flow.ready_at <= cutoff
            ]

            # Prioritize older overdue trades,
            # then earliest readiness time.

            eligible.sort(
                key=lambda f: (
                    f.due_date,
                    f.ready_at,
                    f.trade.trade_id,
                )
            )

            capacity = daily_capacity(
                market,
                day,
                config,
            )

            selected = eligible[:capacity]

            selected_ids = {
                flow.trade.trade_id
                for flow in selected
            }

            for flow in selected:

                settled_dates[
                    flow.trade.trade_id
                ] = day

            # Record the blocker on the original
            # settlement due date.

            for flow in newly_due:

                trade_id = (
                    flow.trade.trade_id
                )

                if trade_id in selected_ids:

                    initial_blockers[
                        trade_id
                    ] = "on_time"

                else:

                    initial_blockers[
                        trade_id
                    ] = classify_blocker(
                        flow,
                        cutoff,
                    )

            pending = [
                flow
                for flow in pending

                if flow.trade.trade_id
                not in selected_ids
            ]

    outcomes = []

    for flow in flows:

        trade_id = flow.trade.trade_id

        settled = settled_dates.get(
            trade_id
        )

        on_time = (
            settled == flow.due_date
        )

        if on_time:

            delay = 0

            cost = 0.0

        else:

            end_date = (
                settled
                if settled is not None
                else CALENDAR_END
            )

            delay = max(
                0,
                (
                    end_date - flow.due_date
                ).days,
            )

            carrying_cost = (
                flow.trade.notional_usd
                * config.annual_delay_rate
                * delay / 365
            )

            cost = (
                config.fixed_failure_cost
                + carrying_cost
            )

        outcomes.append(
            SettlementOutcome(
                flow=flow,

                settled_date=settled,

                initial_blocker=initial_blockers.get(
                    trade_id,
                    "unresolved",
                ),

                delay_calendar_days=delay,

                delay_cost=cost,
            )
        )

    return outcomes


def evaluate_settlement(outcomes):

    total = len(outcomes)

    failed = [
        outcome
        for outcome in outcomes
        if not outcome.on_time
    ]

    on_time = total - len(failed)

    causes = Counter(
        outcome.initial_blocker
        for outcome in failed
    )

    transition_trades = [
        outcome
        for outcome in outcomes

        if outcome.flow.due_date
        == DOUBLE_SETTLEMENT_DATE
    ]

    transition_failed = sum(
        not outcome.on_time
        for outcome in transition_trades
    )

    return {
        "total_trades": total,

        "on_time": on_time,

        "failed": len(failed),

        "on_time_rate": (
            on_time / total
            if total else 0.0
        ),

        "unsettled": sum(
            outcome.settled_date is None
            for outcome in outcomes
        ),

        "failed_notional_usd": sum(
            outcome.flow.trade.notional_usd
            for outcome in failed
        ),

        "total_delay_cost": sum(
            outcome.delay_cost
            for outcome in outcomes
        ),

        "mean_delay_days": (
            sum(
                outcome.delay_calendar_days
                for outcome in failed
            ) / len(failed)

            if failed else 0.0
        ),

        "failure_causes": dict(causes),

        "transition_due": len(
            transition_trades
        ),

        "transition_failed": (
            transition_failed
        ),
    }


def print_results(regime, metrics):

    print(f"\nREGIME: {regime.upper()}")
    print("=" * 65)

    print(
        f"Total trades: "
        f"{metrics['total_trades']}"
    )

    print(
        f"On-time settlements: "
        f"{metrics['on_time']}"
    )

    print(
        f"Settlement failures: "
        f"{metrics['failed']}"
    )

    print(
        f"On-time settlement rate: "
        f"{metrics['on_time_rate']:.2%}"
    )

    print(
        f"Unsettled at study end: "
        f"{metrics['unsettled']}"
    )

    print(
        f"Delayed notional: "
        f"${metrics['failed_notional_usd']:,.2f}"
    )

    print(
        f"Modeled delay cost: "
        f"${metrics['total_delay_cost']:,.2f}"
    )

    print(
        f"Mean delay among failures: "
        f"{metrics['mean_delay_days']:.2f} days"
    )

    print("\nINITIAL FAILURE BLOCKERS")

    for cause, count in (
        metrics["failure_causes"].items()
    ):

        print(f"{cause:26}: {count}")

    print("\nOCTOBER 12")

    print(
        f"Trades due: "
        f"{metrics['transition_due']}"
    )

    print(
        f"Trades failing on due date: "
        f"{metrics['transition_failed']}"
    )


if __name__ == "__main__":

    trades = generate_trades(
        TradeConfig()
    )

    for regime in (
        "t2",
        "t1",
        "migration",
    ):

        flows = run_lifecycle(
            trades,
            regime=regime,
        )

        outcomes = run_settlement(
            flows
        )

        metrics = evaluate_settlement(
            outcomes
        )

        print_results(
            regime,
            metrics,
        )