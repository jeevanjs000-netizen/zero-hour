# Decision Memo: Preparing for T+1

**Subject:** Operational resource allocation for the October 2027 settlement transition

**Status:** Independent simulation study

## Executive recommendation

Under the modeled normal-market conditions, allocate $21,000 of the hypothetical $25,000 implementation budget to two targeted interventions:

- $12,000 for temporary settlement surge capacity.
- $9,000 for additional treasury processing staff.

Retain the remaining $4,000 as unallocated budget pending further operational assessment.

The recommendation is conditional on prevailing market conditions and should not be interpreted as a universally robust solution.

## Business problem

The transition from T+2 to T+1 creates a shorter processing window for matching, instruction preparation and funding.

The overlap of old and new settlement obligations creates a particularly concentrated workload on October 12, 2027.

The principal management challenge is not simply processing transactions faster. It is identifying which constraints prevent transactions from settling on time and allocating limited resources accordingly.

## Evidence

Exhaustive evaluation of 32 intervention combinations identified surge capacity and treasury staffing as the most commercially attractive combination under the assumed budget.

Independent testing across 24 unseen normal-market trade books confirmed:

| Metric | Baseline | Recommended plan |
|---|---:|---:|
| On-time settlement rate | 80.66% | 96.36% |
| Mean settlement failures | 640.50 | 120.38 |
| Mean total modeled cost | $85,976 | $36,336 |
| P95 modeled cost | $135,147 | $41,948 |

The recommended plan reduced average missed settlements by 81.2% and average modeled total costs by 57.7%.

Estimated average net savings were $49,640, with a paired 95% confidence interval of $39,846 to $59,434.

These estimates represent simulated outcomes rather than realized financial savings.

## Why the combination works

Treasury staffing and settlement capacity address complementary constraints.

Additional treasury processing increases the number of trades with sufficient funding available before settlement.

Temporary surge capacity allows more eligible transactions to settle during the concentrated transition workload.

Addressing either constraint independently produces substantially weaker results than addressing both together.

## Alternatives considered

### Full operational upgrade

Implementing all five interventions increases average normal-market reliability to 97.23% but increases total modeled costs to $61,513.

The recommended plan sacrifices 0.87 percentage points of average reliability while reducing total modeled costs by approximately $25,177.

### Stretch plan

Adding extended operational coverage increases implementation spending to $28,500.

The stretch plan achieved the 95% service target in all 24 normal-market holdout simulations, compared with 22 under the recommended plan.

Its average total modeled cost was approximately $6,283 higher.

Management could consider additional budget authorization if the increased observed service reliability justifies the expense. The evidence does not establish that either plan guarantees the target.

## Conditions that invalidate the recommendation

The intervention strategy is sensitive to changes in the operational bottleneck.

In the increased matching-exception scenario, average settlement reliability fell to 45.83%, and the recommended plan increased modeled costs by $8,901.

Under high trade volume, reliability fell to 53.16%.

Under compound stress, reliability fell to 27.61%, despite substantial modeled savings relative to the unmitigated baseline.

These outcomes demonstrate that economic improvement and operational readiness must be assessed separately.

## Implementation priorities

Before the transition:

1. Validate actual settlement processing capacity with relevant infrastructure providers.
2. Confirm treasury operating windows and cross-currency funding availability.
3. Rehearse the double-settlement day using representative trade volumes.
4. Monitor matching exceptions, treasury queue growth and settlement backlogs.
5. Establish responsibilities and escalation procedures across trading, operations, technology and treasury teams.

If matching exceptions or transaction volumes exceed expected conditions, reassess the intervention plan rather than assuming the original allocation remains appropriate.

## What would change my recommendation?

- Evidence that matching is the dominant operational constraint.
- Higher-than-expected trade volumes or funding requirements.
- Different intervention costs or actual external capacity limitations.
- A mandatory reliability requirement that exceeds observed model performance.
- Actual settlement and liquidity data that contradict the synthetic assumptions.

## Conclusion

The most effective operational investment is not necessarily the largest or most technologically sophisticated.

Under normal simulated market conditions, addressing two complementary bottlenecks delivers the strongest modeled commercial outcome among the 32 evaluated plans.

However, changing market conditions can materially alter which interventions are appropriate. Transition readiness therefore requires both targeted preparation and continued assessment of operational constraints.

*All recommendations relate exclusively to a fictional trading firm. The underlying model uses synthetic trade data, simplified settlement processes and hypothetical financial parameters. It is not a forecast of actual market outcomes.*