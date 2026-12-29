from dataclasses import dataclass
from datetime import date, datetime, time
from collections import Counter

import numpy as np

from src.calendars import (
    TRADE_START,
    TRADE_END,
    TRANSITION_DATE,
    business_days,
    local_to_utc,
    settlement_date,
)


MARKET_CURRENCIES = {
    "UK": "GBP",
    "EU": "EUR",
}


# Hypothetical FX conversion rates.
# Used only for consistent valuation.

USD_RATES = {
    "GBP": 1.30,
    "EUR": 1.10,
}


MARKET_HOURS = {
    "UK": (8 * 60, 16 * 60 + 30),

    "EU": (9 * 60, 17 * 60 + 30),
}


@dataclass(frozen=True)
class Trade:

    trade_id: int

    market: str
    currency: str

    trade_date: date
    executed_at: datetime

    notional_local: float
    notional_usd: float

    requires_usd_funding: bool

    has_exception: bool

    matching_minutes: int
    exception_minutes: int
    instruction_minutes: int
    funding_minutes: int

    @property
    def usd_funding_needed(self):

        if self.requires_usd_funding:
            return self.notional_usd

        return 0.0


@dataclass(frozen=True)
class TradeConfig:

    mean_trades_per_day: int = 220

    uk_share: float = 0.55

    usd_funding_probability: float = 0.35

    exception_probability: float = 0.12

    late_trade_probability: float = 0.35

    seed: int = 42


def generate_execution_time(
    rng,
    day,
    market,
    late_probability,
):

    opening, closing = MARKET_HOURS[market]

    late_boundary = closing - 90

    if rng.random() < late_probability:

        minute = int(
            rng.integers(
                late_boundary,
                closing,
            )
        )

    else:

        minute = int(
            rng.integers(
                opening,
                late_boundary,
            )
        )

    local_clock = time(
        minute // 60,
        minute % 60,
    )

    return local_to_utc(
        day,
        local_clock,
        market,
    )


def generate_trades(config):

    if config.mean_trades_per_day < 0:

        raise ValueError(
            "Invalid average trade volume"
        )

    probabilities = [
        config.uk_share,
        config.usd_funding_probability,
        config.exception_probability,
        config.late_trade_probability,
    ]

    if any(
        not 0 <= p <= 1
        for p in probabilities
    ):

        raise ValueError(
            "Probabilities must be between 0 and 1"
        )

    rng = np.random.default_rng(
        config.seed
    )

    trades = []

    trade_id = 0

    days = business_days(
        TRADE_START,
        TRADE_END,
        "UK",
    )

    for day in days:

        daily_volume = int(
            rng.poisson(
                config.mean_trades_per_day
            )
        )

        for _ in range(daily_volume):

            market = (
                "UK"
                if rng.random() < config.uk_share
                else "EU"
            )

            currency = MARKET_CURRENCIES[
                market
            ]

            executed_at = (
                generate_execution_time(
                    rng,
                    day,
                    market,
                    config.late_trade_probability,
                )
            )

            notional = float(
                np.clip(
                    rng.lognormal(
                        mean=np.log(100_000),
                        sigma=0.75,
                    ),
                    10_000,
                    1_500_000,
                )
            )

            notional = round(notional, 2)

            notional_usd = round(
                notional * USD_RATES[currency],
                2,
            )

            requires_usd_funding = (
                rng.random()
                < config.usd_funding_probability
            )

            has_exception = (
                rng.random()
                < config.exception_probability
            )

            matching_minutes = int(
                rng.integers(2, 6)
            )

            additional_work = int(
                rng.integers(15, 61)
            )

            instruction_minutes = int(
                rng.integers(1, 5)
            )

            funding_work = int(
                rng.integers(10, 36)
            )

            trades.append(
                Trade(
                    trade_id=trade_id,

                    market=market,
                    currency=currency,

                    trade_date=day,
                    executed_at=executed_at,

                    notional_local=notional,
                    notional_usd=notional_usd,

                    requires_usd_funding=(
                        requires_usd_funding
                    ),

                    has_exception=has_exception,

                    matching_minutes=(
                        matching_minutes
                    ),

                    exception_minutes=(
                        additional_work
                        if has_exception
                        else 0
                    ),

                    instruction_minutes=(
                        instruction_minutes
                    ),

                    funding_minutes=(
                        funding_work
                        if requires_usd_funding
                        else 0
                    ),
                )
            )

            trade_id += 1

    return sorted(
        trades,
        key=lambda t: (
            t.executed_at,
            t.trade_id,
        ),
    )


def trade_summary(trades):

    print("ZERO HOUR - SYNTHETIC TRADE BOOK")
    print("=" * 65)

    print(f"Total trades: {len(trades)}")

    if not trades:
        return

    total_notional = sum(
        t.notional_usd for t in trades
    )

    exceptions = sum(
        t.has_exception for t in trades
    )

    funding_trades = sum(
        t.requires_usd_funding
        for t in trades
    )

    funding_value = sum(
        t.usd_funding_needed
        for t in trades
    )

    print(
        f"Total notional (USD equivalent): "
        f"{total_notional:,.2f}"
    )

    print(
        f"Matching exceptions: "
        f"{exceptions} "
        f"({exceptions / len(trades):.2%})"
    )

    print(
        f"USD-funded trades: "
        f"{funding_trades} "
        f"({funding_trades / len(trades):.2%})"
    )

    print(
        f"Total USD funding demand: "
        f"{funding_value:,.2f}"
    )

    print("\nMARKET DISTRIBUTION")
    print("-" * 65)

    counts = Counter(
        t.market for t in trades
    )

    for market, count in counts.items():

        print(f"{market}: {count} trades")

    print("\nTRANSITION PERIOD")
    print("-" * 65)

    daily_due = Counter()

    for trade in trades:

        due = settlement_date(
            trade.trade_date,
            trade.market,
            "migration",
        )

        daily_due[due] += 1

    for day in sorted(daily_due):

        if (
            date(2027, 10, 7)
            <= day
            <= date(2027, 10, 15)
        ):

            print(
                f"{day}: "
                f"{daily_due[day]} trades due"
            )

    print("\nSAMPLE TRADES")
    print("-" * 65)

    for trade in trades[:3]:

        print(trade)


if __name__ == "__main__":

    config = TradeConfig()

    trades = generate_trades(config)

    trade_summary(trades)