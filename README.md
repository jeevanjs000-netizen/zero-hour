# Zero Hour

### Settlement transition simulation and operational investment optimization

Zero Hour is a decision-support simulator exploring
the operational and commercial consequences of the
UK and EU transition from T+2 to T+1 securities
settlement in October 2027.

The project investigates a central question:

**How should a trading firm allocate limited resources
to prepare for a compressed settlement cycle?**

## Executive findings

Across 12 planning trade books, exhaustive evaluation
of 32 intervention combinations identified a $21,000
plan combining temporary settlement surge capacity
with additional treasury staffing.

Independent evaluation across 24 unseen normal-market
trade books produced the following results:

| Metric | Baseline | Optimized |
|---|---:|---:|
| On-time settlement | 80.66% | 96.36% |
| Mean missed settlements | 640.50 | 120.38 |
| Mean total modeled cost | $85,976 | $36,336 |
| P95 total modeled cost | $135,147 | $41,948 |

Average modeled net savings were $49,640,
with a 95% confidence interval of
$39,846 to $59,434.

The optimized plan was financially beneficial in
all 24 normal-market test simulations, but met
the 95% settlement reliability target in only 22.

Stress testing revealed significant limitations:
increasing matching exceptions substantially
reduced the effectiveness of the recommended plan.

All financial results are synthetic estimates,
not actual trading-firm losses or savings.

## Regulatory motivation

The UK and EU are scheduled to adopt T+1 settlement
on 11 October 2027.

The transition creates an overlapping settlement
obligation on 12 October:

- Trades executed on Friday 8 October under T+2.
- Trades executed on Monday 11 October under T+1.

Both groups are scheduled to settle on Tuesday
12 October.

The migration date also coincides with a US
Federal Reserve holiday.

These interacting calendar constraints provide
the motivation for the simulation.

The modeled treasury operating hours and holiday
restrictions are simplified assumptions, not
a complete representation of payment-system rules.

## Research methodology

### 1. Synthetic trade generation

The simulator generates reproducible trade books
containing:

- UK and EU securities transactions
- Trade execution timestamps
- GBP and EUR notionals
- USD funding requirements
- Matching exceptions
- Processing durations
- Settlement obligations

### 2. Trade lifecycle

Each transaction proceeds through matching,
instruction preparation and funding.

After matching, instruction preparation and funding
can occur in parallel.

A trade becomes eligible for settlement once both
requirements are completed.

Finite processing capacity, operating windows,
time zones and simplified holiday calendars
create realistic operational constraints within
the hypothetical model.

### 3. Settlement engine

Three settlement regimes are compared:

- T+2 throughout the study period
- T+1 throughout the study period
- Migration from T+2 to T+1

Trades that miss their original settlement date
remain eligible for later processing.

The model prioritizes overdue obligations before
newer eligible obligations.

An initial failure blocker is recorded for each
missed settlement.

### 4. Intervention design

Five operational improvements are evaluated:

| Intervention | Implementation cost |
|---|---:|
| Automation | $12,000 |
| Extended operational coverage | $7,500 |
| Additional treasury staff | $9,000 |
| Prefunding | $9,390.41 |
| Temporary settlement surge capacity | $12,000 |

Prefunding is modeled using a finite $12 million
USD-equivalent liquidity buffer.

Its cost includes a hypothetical financing charge
and setup expense, rather than treating the entire
funding principal as an expense.

All intervention parameters and costs are
experimental assumptions.

### 5. Budget optimization

All 32 possible intervention combinations are
evaluated across 12 planning trade books.

The optimizer supports two objectives:

- Minimizing implementation and delay costs.
- Maximizing settlement reliability within a budget.

A Pareto frontier identifies non-dominated
cost-reliability trade-offs.

Planning seeds: 100-111.

### 6. Independent evaluation

The selected plans are frozen before evaluation
on unseen trade books.

Six policies are compared across eight market
conditions and 24 independent seeds:

- Normal market
- High trade volume
- Funding-heavy market
- Increased matching exceptions
- Treasury disruption
- Late execution
- Settlement capacity disruption
- Compound stress

Holdout seeds: 1000-1023.

Total optimization simulations: 384.

Total holdout policy simulations: 1,152.

Paired comparisons use the same synthetic trade
book for competing policies within each scenario.

## Single trade-book experiment

Using seed 42, the original unmitigated settlement
regimes produce:

| Regime | On-time rate | Missed settlements |
|---|---:|---:|
| T+2 | 99.67% | 11 |
| T+1 | 91.42% | 289 |
| Migration | 83.59% | 553 |

The migration creates 463 settlement obligations
on October 12, with 198 missing their due date.

This illustrates how overlapping obligations
can create a temporary bottleneck and subsequent
backlog propagation.

## Stress-test findings

| Scenario | Optimized reliability | Net modeled savings |
|---|---:|---:|
| Normal | 96.36% | $49,640 |
| High volume | 53.16% | $137,518 |
| Funding heavy | 87.81% | $207,457 |
| Matching exceptions | 45.83% | -$8,901 |
| Treasury disruption | 95.33% | $136,355 |
| Late execution | 93.39% | $47,793 |
| Capacity disruption | 87.54% | $163,291 |
| Compound stress | 27.61% | $315,697 |

A positive net saving does not necessarily indicate
acceptable operational reliability.

The matching-exception scenario demonstrates
that a previously effective intervention can
become economically unattractive when the
dominant bottleneck changes.

## Interactive application

The Streamlit application contains three sections:

1. Transition simulator
2. Investment planner
3. Stress laboratory

Users can compare settlement regimes, change
market conditions, evaluate intervention plans
under budget constraints, and explore the
distribution of holdout outcomes.

## Project structure

    zero-hour/
    ├── src/
    │   ├── calendars.py
    │   ├── trades.py
    │   ├── lifecycle.py
    │   ├── settlement.py
    │   └── interventions.py
    ├── experiments/
    │   ├── optimize.py
    │   └── benchmark.py
    ├── results/
    ├── tests/
    ├── app.py
    ├── decision_memo.md
    ├── requirements.txt
    └── README.md

## Reproduce the experiments

Run the following commands from the project root.

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Run intervention analysis:

```bash
python -m src.interventions
```

Run budget optimization:

```bash
python -m experiments.optimize
```

Run independent evaluation:

```bash
python -m experiments.benchmark
```

Launch the dashboard:

```bash
python -m streamlit run app.py
```

## Performance metrics

On-time settlement rate:
proportion of trades completed on their original
settlement due date.

Delayed notional:
total transaction value associated with missed
settlements. This is not equivalent to financial loss.

Modeled delay cost:
hypothetical fixed failure expense plus a
notional-dependent financing charge for lateness.

Total modeled cost:
implementation expenses plus remaining modeled
delay costs.

Net savings:
baseline modeled cost minus intervention-plan
modeled cost.

## Limitations

- No proprietary trading or settlement data is used.
- The trade distribution is synthetic.
- Holiday calendars and treasury operating windows
  are simplified.
- Portfolio-level cash netting is not modeled.
- Processing capacities and intervention costs
  are hypothetical.
- Actual settlement penalty regimes are not modeled.
- Outstanding trades produce lower-bound delay
  cost estimates at the simulation horizon.
- Confidence intervals quantify Monte Carlo
  uncertainty under the model, not uncertainty
  about actual future trading conditions.
- Tail estimates from 24 scenarios per condition
  should be interpreted cautiously.

## Further research

- Dynamic intervention triggers based on queue growth.
- Calibration against actual settlement statistics.
- Alternative due-date-aware processing policies.
- Portfolio-level liquidity and cash-netting models.
- Cross-border custodian and counterparty dependencies.
- Robust optimization across uncertain market conditions.

## Primary sources

- [UK Accelerated Settlement Taskforce](https://www.gov.uk/government/publications/accelerated-settlement-t1/accelerated-settlement-taskforce-terms-of-reference-from-february-2025)
- [ESMA: T+1 settlement transition](https://www.esma.europa.eu/press-news/esma-news/one-year-go-t1-settlement-regulatory-framework-complete-now-lets-make-it)
- [London Stock Exchange: T+1 Settlement Factsheet, December 2026](https://docs.londonstockexchange.com/resources/lse-notices/2026/12/04/t1-standard-settlement-factsheet-december-2026.pdf)
- [Federal Reserve Financial Services: Holiday Schedules](https://www.frbservices.org/about/holiday-schedules/)

Zero Hour is an independent educational research
project and is not affiliated with any trading firm,
exchange or regulatory institution.