from dataclasses import dataclass
from datetime import time, timedelta
from bisect import bisect_right
from heapq import heapify, heappop, heappush
from math import ceil
from statistics import mean

from src.calendars import (
    CALENDAR_START,
    CALENDAR_END,
    business_days,
    local_to_utc,
    settlement_date,
)

from src.trades import (
    Trade,
    TradeConfig,
    generate_trades,
)


@dataclass(frozen=True)
class LifecycleConfig:

    matching_workers: int = 4

    instruction_workers: int = 2

    funding_workers: int = 4

    ops_open_hour: int = 8
    ops_close_hour: int = 18

    funding_open_hour: int = 9
    funding_close_hour: int = 17

    matching_multiplier: float = 1.0
    exception_multiplier: float = 1.0
    instruction_multiplier: float = 1.0


@dataclass(frozen=True)
class StageTiming:

    queued_at: object
    started_at: object
    completed_at: object

    work_minutes: int

    @property
    def waiting_minutes(self):

        if self.started_at is None:
            return None

        return (
            self.started_at - self.queued_at
        ).total_seconds() / 60


@dataclass(frozen=True)
class TradeFlow:

    trade: Trade

    due_date: object

    matching: object
    instruction: object
    funding: object

    funding_ready_at: object

    prefunded: bool = False

    @property
    def ready_at(self):

        if self.instruction is None:
            return None

        instruction_ready = (
            self.instruction.completed_at
        )

        if instruction_ready is None:
            return None

        if self.funding_ready_at is None:
            return None

        return max(
            instruction_ready,
            self.funding_ready_at,
        )


def build_work_windows(
    calendar,
    location,
    opening,
    closing,
):

    if not 0 <= opening < closing <= 23:

        raise ValueError(
            "Invalid working hours"
        )

    windows = []

    days = business_days(
        CALENDAR_START,
        CALENDAR_END,
        calendar,
    )

    for day in days:

        start = local_to_utc(
            day,
            time(opening),
            location,
        )

        end = local_to_utc(
            day,
            time(closing),
            location,
        )

        windows.append(
            (start, end)
        )

    return windows


def consume_work(
    earliest,
    duration_minutes,
    windows,
    window_ends,
):

    index = bisect_right(
        window_ends,
        earliest,
    )

    remaining = timedelta(
        minutes=duration_minutes
    )

    started_at = None

    while index < len(windows):

        opening, closing = windows[index]

        cursor = max(
            earliest,
            opening,
        )

        if started_at is None:

            started_at = cursor

        available = closing - cursor

        if remaining <= available:

            completed_at = (
                cursor + remaining
            )

            return (
                started_at,
                completed_at,
            )

        remaining -= available

        index += 1

    return started_at, None


def run_stage(
    jobs,
    workers,
    windows,
):

    if workers < 1:

        raise ValueError(
            "At least one worker is required"
        )

    if not windows:

        raise ValueError(
            "No available working windows"
        )

    worker_availability = [
        windows[0][0]
        for _ in range(workers)
    ]

    heapify(worker_availability)

    window_ends = [
        end
        for _, end in windows
    ]

    results = {}

    jobs = sorted(
        jobs,
        key=lambda job: (
            job[1],
            job[0],
        ),
    )

    for trade_id, queued_at, duration in jobs:

        available_at = heappop(
            worker_availability
        )

        earliest = max(
            queued_at,
            available_at,
        )

        started, completed = consume_work(
            earliest,
            duration,
            windows,
            window_ends,
        )

        results[trade_id] = StageTiming(
            queued_at=queued_at,
            started_at=started,
            completed_at=completed,
            work_minutes=duration,
        )

        next_available = (
            completed
            if completed is not None
            else windows[-1][1]
        )

        heappush(
            worker_availability,
            next_available,
        )

    return results


def run_lifecycle(
    trades,
    regime="migration",
    config=None,
    prefunded_trade_ids=None,
):

    if config is None:

        config = LifecycleConfig()

    if prefunded_trade_ids is None:

        prefunded_trade_ids = set()

    multipliers = [
        config.matching_multiplier,
        config.exception_multiplier,
        config.instruction_multiplier,
    ]

    if any(x <= 0 for x in multipliers):

        raise ValueError(
            "Work multipliers must be positive"
        )

    ops_windows = build_work_windows(
        "UK",
        "UK",
        config.ops_open_hour,
        config.ops_close_hour,
    )

    funding_windows = build_work_windows(
        "USD",
        "USD",
        config.funding_open_hour,
        config.funding_close_hour,
    )

    # Stage 1: Matching and exceptions.

    matching_jobs = []

    for trade in trades:

        work = ceil(
            trade.matching_minutes
            * config.matching_multiplier

            + trade.exception_minutes
            * config.exception_multiplier
        )

        matching_jobs.append(
            (
                trade.trade_id,
                trade.executed_at,
                max(1, work),
            )
        )

    matching = run_stage(
        matching_jobs,
        config.matching_workers,
        ops_windows,
    )

    # Stages 2 and 3:
    # Instructions and currency funding
    # can proceed in parallel after matching.

    instruction_jobs = []
    funding_jobs = []

    for trade in trades:

        matched_at = matching[
            trade.trade_id
        ].completed_at

        if matched_at is None:

            continue

        instruction_work = max(
            1,
            ceil(
                trade.instruction_minutes
                * config.instruction_multiplier
            ),
        )

        instruction_jobs.append(
            (
                trade.trade_id,
                matched_at,
                instruction_work,
            )
        )

        if (
            trade.requires_usd_funding
            and trade.trade_id
            not in prefunded_trade_ids
        ):

            funding_jobs.append(
                (
                    trade.trade_id,
                    matched_at,
                    trade.funding_minutes,
                )
            )

    instructions = run_stage(
        instruction_jobs,
        config.instruction_workers,
        ops_windows,
    )

    funding = run_stage(
        funding_jobs,
        config.funding_workers,
        funding_windows,
    )

    # Assemble trade-level lifecycle results.

    flows = []

    for trade in trades:

        trade_id = trade.trade_id

        prefunded = (
            trade.requires_usd_funding
            and trade_id in prefunded_trade_ids
        )

        funding_stage = funding.get(
            trade_id
        )

        if (
            not trade.requires_usd_funding
            or prefunded
        ):

            funding_ready = trade.executed_at

        elif funding_stage is not None:

            funding_ready = (
                funding_stage.completed_at
            )

        else:

            funding_ready = None

        flows.append(
            TradeFlow(
                trade=trade,

                due_date=settlement_date(
                    trade.trade_date,
                    trade.market,
                    regime,
                ),

                matching=matching.get(
                    trade_id
                ),

                instruction=instructions.get(
                    trade_id
                ),

                funding=funding_stage,

                funding_ready_at=funding_ready,

                prefunded=prefunded,
            )
        )

    return flows


def print_lifecycle_summary(flows):

    print("ZERO HOUR - TRADE LIFECYCLE")
    print("=" * 65)

    ready = 0
    not_ready = 0

    for flow in flows:

        # Hypothetical internal settlement cutoff.
        cutoff = local_to_utc(
            flow.due_date,
            time(15, 0),
            flow.trade.market,
        )

        if (
            flow.ready_at is not None
            and flow.ready_at <= cutoff
        ):

            ready += 1

        else:

            not_ready += 1

    print(f"Total trades: {len(flows)}")

    print(
        f"Ready by internal cutoff: {ready}"
    )

    print(
        f"Not ready by cutoff: {not_ready}"
    )

    print("\nQUEUE WAITING TIMES")
    print("-" * 65)

    for stage_name in (
        "matching",
        "instruction",
        "funding",
    ):

        waits = []

        for flow in flows:

            stage = getattr(
                flow,
                stage_name,
            )

            if (
                stage is not None
                and stage.waiting_minutes
                is not None
            ):

                waits.append(
                    stage.waiting_minutes
                )

        if waits:

            print(
                f"{stage_name:15} "
                f"Mean wait: "
                f"{mean(waits):.2f} minutes"
            )

    print("\nSAMPLE CROSS-BORDER TRADE")
    print("-" * 65)

    sample = next(
        (
            f for f in flows
            if f.trade.requires_usd_funding
            and f.trade.has_exception
        ),
        None,
    )

    if sample is not None:

        print(
            f"Trade ID: {sample.trade.trade_id}"
        )

        print(
            f"Executed: "
            f"{sample.trade.executed_at}"
        )

        print(
            f"Matching complete: "
            f"{sample.matching.completed_at}"
        )

        print(
            f"Instruction complete: "
            f"{sample.instruction.completed_at if sample.instruction else None}"
        )

        print(
            f"Funding ready: "
            f"{sample.funding_ready_at}"
        )

        print(
            f"Ready for settlement: "
            f"{sample.ready_at}"
        )

        print(
            f"Settlement due: "
            f"{sample.due_date}"
        )


if __name__ == "__main__":

    trades = generate_trades(
        TradeConfig()
    )

    flows = run_lifecycle(
        trades,
        regime="migration",
    )

    print_lifecycle_summary(flows)