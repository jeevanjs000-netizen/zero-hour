from datetime import (
    date,
    datetime,
    time,
    timedelta,
    timezone,
)

from collections import Counter
from zoneinfo import ZoneInfo


TRANSITION_DATE = date(2027, 10, 11)

CALENDAR_START = date(2027, 10, 1)
CALENDAR_END = date(2027, 11, 5)

TRADE_START = date(2027, 10, 4)
TRADE_END = date(2027, 10, 22)


# Simplified calendars for the study window.
# UK and EU calendars are settlement-calendar
# proxies, not complete exchange/CSD calendars.

HOLIDAYS = {
    "UK": set(),

    "EU": set(),

    "USD": {
        date(2027, 10, 11),
    },
}


TIME_ZONES = {
    "UK": "Europe/London",
    "EU": "Europe/Berlin",
    "USD": "America/New_York",
    "SG": "Asia/Singapore",
}


def is_business_day(day, calendar):

    if calendar not in HOLIDAYS:

        raise ValueError(
            f"Unknown calendar: {calendar}"
        )

    if not CALENDAR_START <= day <= CALENDAR_END:

        raise ValueError(
            f"Date outside study window: {day}"
        )

    return (
        day.weekday() < 5
        and day not in HOLIDAYS[calendar]
    )


def add_business_days(day, count, calendar):

    if count < 0:

        raise ValueError(
            "Business-day count cannot be negative"
        )

    is_business_day(day, calendar)

    current = day
    remaining = count

    while remaining > 0:

        current += timedelta(days=1)

        if is_business_day(current, calendar):

            remaining -= 1

    return current


def business_days(start, end, calendar):

    days = []

    current = start

    while current <= end:

        if is_business_day(current, calendar):

            days.append(current)

        current += timedelta(days=1)

    return days


def settlement_cycle(trade_date, regime):

    if regime == "t2":
        return 2

    if regime == "t1":
        return 1

    if regime == "migration":

        if trade_date < TRANSITION_DATE:
            return 2

        return 1

    raise ValueError(
        f"Unknown regime: {regime}"
    )


def settlement_date(
    trade_date,
    market,
    regime="migration",
):

    if market not in ("UK", "EU"):

        raise ValueError(
            f"Unsupported settlement market: {market}"
        )

    if not is_business_day(trade_date, market):

        raise ValueError(
            f"Invalid trade date: {trade_date}"
        )

    cycle = settlement_cycle(
        trade_date,
        regime,
    )

    return add_business_days(
        trade_date,
        cycle,
        market,
    )


def local_to_utc(day, clock, location):

    local_datetime = datetime.combine(
        day,
        clock,
        tzinfo=ZoneInfo(TIME_ZONES[location]),
    )

    return local_datetime.astimezone(
        timezone.utc
    )


def transition_summary():

    print("ZERO HOUR")
    print("=" * 70)

    print(
        f"Transition date: {TRANSITION_DATE}"
    )

    print("\nSETTLEMENT DATE COMPARISON")
    print("-" * 70)

    print(
        f"{'Trade date':15}"
        f"{'T+2':15}"
        f"{'T+1':15}"
        f"{'Migration':15}"
    )

    days = business_days(
        date(2027, 10, 7),
        date(2027, 10, 13),
        "UK",
    )

    for day in days:

        t2 = settlement_date(
            day, "UK", "t2"
        )

        t1 = settlement_date(
            day, "UK", "t1"
        )

        migration = settlement_date(
            day, "UK", "migration"
        )

        print(
            f"{str(day):15}"
            f"{str(t2):15}"
            f"{str(t1):15}"
            f"{str(migration):15}"
        )

    print("\nUSD FUNDING CALENDAR")
    print("-" * 70)

    day = TRANSITION_DATE

    print(
        f"UK business day: "
        f"{is_business_day(day, 'UK')}"
    )

    print(
        f"EU business day: "
        f"{is_business_day(day, 'EU')}"
    )

    print(
        f"USD funding business day: "
        f"{is_business_day(day, 'USD')}"
    )

    print("\nDOUBLE SETTLEMENT DEMONSTRATION")
    print("-" * 70)

    due_counts = Counter()

    trade_days = business_days(
        TRADE_START,
        TRADE_END,
        "UK",
    )

    for trade_day in trade_days:

        due = settlement_date(
            trade_day,
            "UK",
            "migration",
        )

        # Illustrative volume of 100 trades per day.
        due_counts[due] += 100

    for day in sorted(due_counts):

        if date(2027, 10, 7) <= day <= date(2027, 10, 15):

            print(
                f"{day}: "
                f"{due_counts[day]} trades due"
            )

    print("\nTIME ZONE COMPARISON")
    print("-" * 70)

    for location in TIME_ZONES:

        converted = local_to_utc(
            TRANSITION_DATE,
            time(9, 0),
            location,
        )

        print(
            f"{location:5} "
            f"09:00 local = "
            f"{converted.strftime('%H:%M')} UTC"
        )


if __name__ == "__main__":

    transition_summary()