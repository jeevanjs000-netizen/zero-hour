from pathlib import Path
from dataclasses import replace

import altair as alt
import pandas as pd
import streamlit as st

from src.trades import TradeConfig, generate_trades
from src.lifecycle import LifecycleConfig
from src.settlement import SettlementConfig
from src.interventions import simulate_plan

from experiments.optimize import select_plan
from experiments.benchmark import SCENARIOS, load_plans


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"

POLICY_LABELS = {
    "baseline": "No intervention",
    "treasury_only": "Treasury staff",
    "surge_only": "Surge capacity",
    "optimized": "Optimized plan",
    "stretch": "Stretch plan",
    "all_interventions": "All interventions",
}

SCENARIO_LABELS = {
    "normal": "Normal market",
    "high_volume": "High trade volume",
    "funding_heavy": "Funding-heavy market",
    "matching_exceptions": "Matching exceptions",
    "treasury_disruption": "Treasury disruption",
    "late_execution": "Late execution",
    "capacity_disruption": "Capacity disruption",
    "compound_stress": "Compound stress",
}

COLORS = [
    "#64748b",
    "#0d9488",
    "#d69e48",
    "#4f79d9",
    "#a78bfa",
    "#e87979",
]


st.set_page_config(
    page_title="Zero Hour | Settlement Readiness",
    page_icon="⏳",
    layout="wide",
)


def money(value):
    return f"${value:,.0f}"


def readable_plan(name):
    return name.replace("_", " ").title()


def label_policy(name):
    return POLICY_LABELS.get(name, name)


def label_scenario(name):
    return SCENARIO_LABELS.get(name, name)


def rate(metrics):
    return (
        100 * metrics["on_time"]
        / metrics["total_trades"]
    )


@st.cache_data(show_spinner=False)
def run_case(seed, scenario, options, regime):

    trade_changes, life_changes, settlement_changes = (
        SCENARIOS[scenario]
    )

    trades = generate_trades(
        replace(
            TradeConfig(seed=seed),
            **trade_changes,
        )
    )

    lifecycle_config = replace(
        LifecycleConfig(),
        **life_changes,
    )

    settlement_config = replace(
        SettlementConfig(),
        **settlement_changes,
    )

    outcomes, metrics = simulate_plan(
        trades,
        options=options,
        regime=regime,
        lifecycle_config=lifecycle_config,
        settlement_config=settlement_config,
    )

    records = []

    for outcome in outcomes:

        records.append({
            "date": pd.Timestamp(
                outcome.flow.due_date
            ),
            "due": 1,
            "failed": int(not outcome.on_time),
        })

    daily = (
        pd.DataFrame(records)
        .groupby("date", as_index=False)
        .sum()
    )

    return metrics, daily


def read_results():

    filenames = [
        "plan_summary.csv",
        "pareto_frontier.csv",
        "holdout_runs.csv",
        "holdout_summary.csv",
        "holdout_comparisons.csv",
    ]

    missing = [
        name for name in filenames
        if not (RESULTS / name).exists()
    ]

    if missing:

        st.error(
            "Missing result files: "
            + ", ".join(missing)
        )

        st.info(
            "Run the optimization and benchmark "
            "experiments before launching this app."
        )

        st.stop()

    return [
        pd.read_csv(RESULTS / name)
        for name in filenames
    ]


planning, frontier, holdout, stress, comparisons = (
    read_results()
)

plans = load_plans()


st.title("Zero Hour")

st.caption(
    "T+1 settlement transition · "
    "Operational readiness and capital allocation"
)

st.info(
    "Simulation of a fictional trading firm migrating "
    "to next-day settlement on 11 October 2027. "
    "All trade data and financial estimates are synthetic."
)

live_tab, planner_tab, stress_tab = st.tabs([
    "Transition simulator",
    "Investment planner",
    "Stress laboratory",
])


# ==================================================
# TAB 1: LIVE TRANSITION SIMULATOR
# ==================================================

with live_tab:

    st.subheader("Transition readiness")

    col1, col2, col3 = st.columns(3)

    with col1:

        scenario = st.selectbox(
            "Market conditions",
            options=list(SCENARIOS),
            format_func=label_scenario,
        )

    with col2:

        policy = st.selectbox(
            "Intervention plan",
            options=list(plans),
            index=3,
            format_func=label_policy,
        )

    with col3:

        seed = st.number_input(
            "Simulation seed",
            min_value=0,
            max_value=999999,
            value=42,
            step=1,
        )

    st.caption(
        "Changing the seed generates a different "
        "synthetic trade book."
    )

    with st.spinner("Simulating trade lifecycles..."):

        baseline, baseline_daily = run_case(
            int(seed),
            scenario,
            (),
            "migration",
        )

        selected, selected_daily = run_case(
            int(seed),
            scenario,
            plans[policy],
            "migration",
        )

        t2, t2_daily = run_case(
            int(seed),
            scenario,
            (),
            "t2",
        )

        t1, t1_daily = run_case(
            int(seed),
            scenario,
            (),
            "t1",
        )

    savings = (
        baseline["total_modeled_cost"]
        - selected["total_modeled_cost"]
    )

    a, b, c, d = st.columns(4)

    a.metric(
        "Trades",
        f"{selected['total_trades']:,}",
    )

    b.metric(
        "On-time rate",
        f"{rate(selected):.2f}%",
        f"{rate(selected) - rate(baseline):+.2f} pp",
    )

    c.metric(
        "Missed settlements",
        f"{selected['failed']:,}",
        selected["failed"] - baseline["failed"],
        delta_color="inverse",
    )

    d.metric(
        "Modeled net savings",
        money(savings),
    )

    if rate(selected) >= 95:

        st.success(
            "Selected plan meets the 95% reliability "
            "target in this simulation."
        )

    else:

        st.warning(
            "Selected plan does not meet the 95% "
            "reliability target in this simulation."
        )

    if selected["unsettled"] > 0:

        st.warning(
            f"{selected['unsettled']} trades remain "
            "outstanding at the study end. Modeled "
            "delay costs are lower-bound estimates."
        )

    st.divider()

    st.subheader("Settlement regime comparison")

    regimes = pd.DataFrame([
        {
            "Regime": "T+2",
            "On-time rate": rate(t2),
        },
        {
            "Regime": "T+1",
            "On-time rate": rate(t1),
        },
        {
            "Regime": "Migration",
            "On-time rate": rate(baseline),
        },
        {
            "Regime": "Migration + plan",
            "On-time rate": rate(selected),
        },
    ])

    regime_chart = (
        alt.Chart(regimes)
        .mark_bar(cornerRadiusEnd=4)
        .encode(
            x=alt.X(
                "On-time rate:Q",
                title="On-time settlement (%)",
                scale=alt.Scale(domain=[0, 100]),
            ),
            y=alt.Y(
                "Regime:N",
                sort=[
                    "T+2",
                    "T+1",
                    "Migration",
                    "Migration + plan",
                ],
                title=None,
            ),
            color=alt.Color(
                "Regime:N",
                legend=None,
                scale=alt.Scale(
                    range=COLORS[:4],
                ),
            ),
            tooltip=[
                "Regime:N",
                alt.Tooltip(
                    "On-time rate:Q",
                    format=".2f",
                ),
            ],
        )
        .properties(height=210)
    )

    st.altair_chart(
        regime_chart,
        use_container_width=True,
    )

    st.caption(
        "T+2, T+1 and unmitigated migration use "
        "the same trade book without interventions."
    )

    st.subheader("The double-settlement transition")

    demand_chart = (
        alt.Chart(baseline_daily)
        .mark_bar(color="#64748b")
        .encode(
            x=alt.X(
                "date:T",
                title="Original settlement due date",
            ),
            y=alt.Y(
                "due:Q",
                title="Trades due",
            ),
            tooltip=[
                alt.Tooltip(
                    "date:T",
                    format="%d %b %Y",
                ),
                "due:Q",
            ],
        )
        .properties(height=240)
    )

    transition_marker = (
        alt.Chart(pd.DataFrame({
            "date": [pd.Timestamp("2027-10-12")]
        }))
        .mark_rule(
            color="#e87979",
            strokeWidth=2,
            strokeDash=[5, 4],
        )
        .encode(x="date:T")
    )

    st.altair_chart(
        demand_chart + transition_marker,
        use_container_width=True,
    )

    st.caption(
        "October 12 is marked by the dashed line. "
        "T+2 and T+1 settlement obligations overlap."
    )

    before = baseline_daily.copy()
    before["Policy"] = "Baseline"

    after = selected_daily.copy()
    after["Policy"] = "Selected plan"

    failure_data = pd.concat(
        [before, after],
        ignore_index=True,
    )

    failures_chart = (
        alt.Chart(failure_data)
        .mark_line(
            point=True,
            strokeWidth=2.5,
        )
        .encode(
            x=alt.X(
                "date:T",
                title="Original settlement due date",
            ),
            y=alt.Y(
                "failed:Q",
                title="Missed settlements",
            ),
            color=alt.Color(
                "Policy:N",
                scale=alt.Scale(
                    domain=["Baseline", "Selected plan"],
                    range=["#e87979", "#0d9488"],
                ),
            ),
            tooltip=[
                "Policy:N",
                alt.Tooltip("date:T", format="%d %b"),
                "failed:Q",
            ],
        )
        .properties(height=280)
    )

    st.altair_chart(
        failures_chart + transition_marker,
        use_container_width=True,
    )

    left, right = st.columns(2)

    with left:

        st.subheader("Initial failure blockers")

        blocker_rows = []

        for name, metrics in [
            ("Baseline", baseline),
            ("Selected plan", selected),
        ]:

            for cause, count in (
                metrics["failure_causes"].items()
            ):

                blocker_rows.append({
                    "Policy": name,
                    "Blocker": cause,
                    "Failures": count,
                })

        if blocker_rows:

            blockers = pd.DataFrame(blocker_rows)

            st.altair_chart(
                alt.Chart(blockers)
                .mark_bar()
                .encode(
                    x="Failures:Q",
                    y=alt.Y(
                        "Blocker:N",
                        title=None,
                    ),
                    color="Policy:N",
                    tooltip=[
                        "Blocker:N",
                        "Policy:N",
                        "Failures:Q",
                    ],
                )
                .properties(height=230),
                use_container_width=True,
            )

        else:

            st.success("No initial failure blockers.")

    with right:

        st.subheader("Commercial impact")

        costs = pd.DataFrame([
            {
                "Policy": "Baseline",
                "Delay cost": (
                    baseline["total_delay_cost"]
                ),
                "Implementation": 0,
            },
            {
                "Policy": "Selected plan",
                "Delay cost": (
                    selected["total_delay_cost"]
                ),
                "Implementation": (
                    selected["intervention_cost"]
                ),
            },
        ])

        cost_data = costs.melt(
            id_vars="Policy",
            var_name="Cost type",
            value_name="Cost",
        )

        st.altair_chart(
            alt.Chart(cost_data)
            .mark_bar()
            .encode(
                x=alt.X(
                    "Policy:N",
                    title=None,
                ),
                y=alt.Y(
                    "Cost:Q",
                    title="Modeled cost ($)",
                ),
                color="Cost type:N",
                tooltip=[
                    "Policy:N",
                    "Cost type:N",
                    alt.Tooltip(
                        "Cost:Q",
                        format=",.2f",
                    ),
                ],
            )
            .properties(height=230),
            use_container_width=True,
        )


# ==================================================
# TAB 2: INVESTMENT PLANNER
# ==================================================

with planner_tab:

    st.subheader("Allocate the intervention budget")

    st.caption(
        "Based on 32 plans evaluated across "
        "12 planning trade books."
    )

    budget = st.slider(
        "Implementation budget ($)",
        min_value=0,
        max_value=50000,
        value=25000,
        step=500,
    )

    objective = st.radio(
        "Management objective",
        ["Minimize total cost", "Maximize reliability"],
        horizontal=True,
    )

    objective_key = (
        "cost"
        if objective == "Minimize total cost"
        else "reliability"
    )

    best = select_plan(
        planning,
        budget,
        objective_key,
    )

    st.success(
        "Recommended plan: "
        + readable_plan(best["plan"])
    )

    a, b, c, d = st.columns(4)

    a.metric(
        "Implementation spend",
        money(best["intervention_cost"]),
    )

    b.metric(
        "Remaining budget",
        money(budget - best["intervention_cost"]),
    )

    c.metric(
        "Average reliability",
        f"{best['mean_on_time_pct']:.2f}%",
    )

    d.metric(
        "Expected net savings",
        money(best["net_savings"]),
    )

    st.subheader("Cost–reliability trade-off")

    plot_data = planning.copy()

    plot_data["Affordability"] = (
        plot_data["intervention_cost"]
        .apply(
            lambda cost:
            "Within budget"
            if cost <= budget
            else "Over budget"
        )
    )

    points = (
        alt.Chart(plot_data)
        .mark_circle(size=105, opacity=0.85)
        .encode(
            x=alt.X(
                "intervention_cost:Q",
                title="Implementation cost ($)",
            ),
            y=alt.Y(
                "mean_on_time_pct:Q",
                title="Average reliability (%)",
                scale=alt.Scale(zero=False),
            ),
            color=alt.Color(
                "Affordability:N",
                scale=alt.Scale(
                    domain=[
                        "Within budget",
                        "Over budget",
                    ],
                    range=[
                        "#0d9488",
                        "#64748b",
                    ],
                ),
            ),
            tooltip=[
                "plan:N",
                alt.Tooltip(
                    "intervention_cost:Q",
                    format=",.2f",
                ),
                alt.Tooltip(
                    "mean_on_time_pct:Q",
                    format=".2f",
                ),
                alt.Tooltip(
                    "mean_total_cost:Q",
                    format=",.2f",
                ),
            ],
        )
    )

    frontier_line = (
        alt.Chart(
            frontier.sort_values("intervention_cost")
        )
        .mark_line(
            color="#d69e48",
            strokeWidth=2,
            strokeDash=[5, 3],
        )
        .encode(
            x="intervention_cost:Q",
            y="mean_on_time_pct:Q",
            order="intervention_cost:Q",
        )
    )

    budget_line = (
        alt.Chart(
            pd.DataFrame({"budget": [budget]})
        )
        .mark_rule(
            color="#e87979",
            strokeDash=[4, 3],
        )
        .encode(x="budget:Q")
    )

    st.altair_chart(
        (
            frontier_line
            + points
            + budget_line
        ).properties(height=400),
        use_container_width=True,
    )

    st.caption(
        "Gold dashed line: Pareto frontier. "
        "Red vertical line: selected budget."
    )

    st.subheader("Reliability requirement")

    target = st.slider(
        "Minimum average reliability (%)",
        min_value=90.0,
        max_value=99.0,
        value=95.0,
        step=0.25,
    )

    qualifying = planning[
        (planning["mean_on_time_pct"] >= target)
        &
        (planning["intervention_cost"] <= budget)
    ].sort_values(
        [
            "intervention_cost",
            "mean_total_cost",
        ]
    )

    if qualifying.empty:

        st.warning(
            "No evaluated plan can meet this average "
            "reliability target within the budget."
        )

    else:

        cheapest = qualifying.iloc[0]

        st.success(
            "Cheapest qualifying plan: "
            + readable_plan(cheapest["plan"])
            + " — "
            + money(cheapest["intervention_cost"])
        )

    affordable = planning[
        planning["intervention_cost"] <= budget
    ].sort_values(
        "mean_total_cost"
    )

    st.subheader("Affordable intervention plans")

    st.dataframe(
        affordable[[
            "plan",
            "intervention_cost",
            "mean_on_time_pct",
            "mean_total_cost",
            "net_savings",
        ]].round(2),
        hide_index=True,
        use_container_width=True,
    )


# ==================================================
# TAB 3: STRESS LABORATORY
# ==================================================

with stress_tab:

    st.subheader("Out-of-sample robustness")

    st.caption(
        "1,152 policy simulations across eight "
        "market conditions and 24 unseen seeds."
    )

    selected_stress = st.selectbox(
        "Stress scenario",
        options=list(SCENARIOS),
        format_func=label_scenario,
        key="stress_scenario",
    )

    service_target = st.slider(
        "Service-level target (%)",
        min_value=80.0,
        max_value=99.0,
        value=95.0,
        step=0.5,
        key="stress_target",
    )

    scenario_runs = holdout[
        holdout["scenario"] == selected_stress
    ].copy()

    scenario_runs["target_met"] = (
        scenario_runs["on_time_pct"]
        >= service_target
    )

    target_rates = (
        scenario_runs.groupby(
            "policy",
            as_index=False,
        )["target_met"]
        .mean()
    )

    target_rates["Target success (%)"] = (
        100 * target_rates["target_met"]
    )

    scenario_summary = stress[
        stress["scenario"] == selected_stress
    ].merge(
        target_rates[[
            "policy",
            "Target success (%)",
        ]],
        on="policy",
        validate="one_to_one",
    )

    scenario_summary["Policy"] = (
        scenario_summary["policy"]
        .map(POLICY_LABELS)
    )

    opt = scenario_summary[
        scenario_summary["policy"] == "optimized"
    ].iloc[0]

    comparison = comparisons[
        (comparisons["scenario"] == selected_stress)
        &
        (comparisons["candidate"] == "optimized")
        &
        (comparisons["baseline"] == "baseline")
    ].iloc[0]

    a, b, c, d = st.columns(4)

    a.metric(
        "Optimized reliability",
        f"{opt['mean_on_time_pct']:.2f}%",
    )

    b.metric(
        "Target success rate",
        f"{opt['Target success (%)']:.1f}%",
    )

    c.metric(
        "Worst observed reliability",
        f"{opt['worst_on_time_pct']:.2f}%",
    )

    d.metric(
        "Average net savings",
        money(comparison["mean_net_savings"]),
    )

    if opt["mean_on_time_pct"] < service_target:

        st.warning(
            "The optimized plan fails the selected "
            "average reliability target under "
            "this scenario."
        )

    if comparison["ci_high"] < 0:

        st.error(
            "The optimized plan increases modeled "
            "costs on average under this scenario. "
            "Its estimated savings interval is "
            "entirely negative."
        )

    elif comparison["ci_low"] > 0:

        st.info(
            "The estimated savings interval is "
            "entirely positive. This does not "
            "guarantee operational reliability."
        )

    st.subheader("Fixed-policy comparison")

    comparison_chart = (
        alt.Chart(scenario_summary)
        .mark_circle(size=180, opacity=0.9)
        .encode(
            x=alt.X(
                "mean_total_cost:Q",
                title="Mean modeled total cost ($)",
                scale=alt.Scale(zero=False),
            ),
            y=alt.Y(
                "mean_on_time_pct:Q",
                title="Mean on-time settlement (%)",
                scale=alt.Scale(domain=[0, 100]),
            ),
            color=alt.Color("Policy:N"),
            tooltip=[
                "Policy:N",
                alt.Tooltip(
                    "mean_total_cost:Q",
                    format=",.2f",
                ),
                alt.Tooltip(
                    "mean_on_time_pct:Q",
                    format=".2f",
                ),
                alt.Tooltip(
                    "Target success (%):Q",
                    format=".1f",
                ),
            ],
        )
    )

    target_line = (
        alt.Chart(pd.DataFrame({
            "target": [service_target]
        }))
        .mark_rule(
            color="#e87979",
            strokeDash=[5, 3],
        )
        .encode(y="target:Q")
    )

    st.altair_chart(
        (
            comparison_chart
            + target_line
        ).properties(height=360),
        use_container_width=True,
    )

    st.dataframe(
        scenario_summary[[
            "Policy",
            "mean_on_time_pct",
            "worst_on_time_pct",
            "mean_total_cost",
            "p95_total_cost",
            "Target success (%)",
            "mean_unsettled",
        ]].round(2),
        hide_index=True,
        use_container_width=True,
    )

    st.subheader("Distribution of optimized savings")

    paired = holdout[
        (holdout["scenario"] == selected_stress)
        &
        (holdout["policy"].isin([
            "baseline",
            "optimized",
        ]))
    ].pivot(
        index="seed",
        columns="policy",
        values="total_cost",
    ).reset_index()

    paired["Net savings"] = (
        paired["baseline"]
        - paired["optimized"]
    )

    savings_histogram = (
        alt.Chart(paired)
        .mark_bar(color="#0d9488")
        .encode(
            x=alt.X(
                "Net savings:Q",
                bin=alt.Bin(maxbins=12),
                title="Net savings per simulation ($)",
            ),
            y=alt.Y(
                "count():Q",
                title="Number of trade books",
            ),
            tooltip=["count():Q"],
        )
        .properties(height=260)
    )

    st.altair_chart(
        savings_histogram,
        use_container_width=True,
    )

    st.write(
        "95% estimated confidence interval for "
        "average modeled savings: "
        f"{money(comparison['ci_low'])} to "
        f"{money(comparison['ci_high'])}"
    )

    st.subheader("Robustness across all scenarios")

    overview = stress[
        stress["policy"] == "optimized"
    ].copy()

    overview["Scenario"] = (
        overview["scenario"].map(SCENARIO_LABELS)
    )

    overview["Meets target"] = (
        overview["mean_on_time_pct"] >= service_target
    )

    robustness_chart = (
        alt.Chart(overview)
        .mark_bar(cornerRadiusEnd=4)
        .encode(
            x=alt.X(
                "mean_on_time_pct:Q",
                title="Average reliability (%)",
                scale=alt.Scale(domain=[0, 100]),
            ),
            y=alt.Y(
                "Scenario:N",
                sort="-x",
                title=None,
            ),
            color=alt.Color(
                "Meets target:N",
                scale=alt.Scale(
                    domain=[True, False],
                    range=["#0d9488", "#c95a50"],
                ),
                legend=None,
            ),
            tooltip=[
                "Scenario:N",
                alt.Tooltip(
                    "mean_on_time_pct:Q",
                    format=".2f",
                ),
            ],
        )
    )

    st.altair_chart(
        robustness_chart.properties(height=340),
        use_container_width=True,
    )

    st.caption(
        "Holdout results are for evaluation, not "
        "re-optimization. Confidence intervals and "
        "tail estimates describe synthetic scenarios "
        "and are not forecasts of real market losses."
    )


st.divider()

with st.expander("Model scope and limitations"):

    st.markdown(
        """
        - Synthetic UK and EU trade books.
        - Simplified operational and holiday calendars.
        - Fixed processing capacities and intervention costs.
        - No actual proprietary trading data.
        - Simplified USD funding model.
        - No portfolio-level cash netting.
        - Delay costs are hypothetical, not actual
          regulatory settlement penalties.
        - Outstanding trades create lower-bound
          delay-cost estimates.
        - Single-scenario results must not be
          interpreted as guaranteed outcomes.
        """
    )