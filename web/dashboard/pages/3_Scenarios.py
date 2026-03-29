"""Scenarios page — browse and run evaluation scenarios."""

import streamlit as st
from dotenv import load_dotenv
load_dotenv()

from agents.coordinator import PipelineCoordinator, PipelineInput
from evaluation.scenarios import load_all_scenarios
from pathways.pathway_registry import PathwayRegistry

st.header("Evaluation Scenarios")

scenarios = load_all_scenarios()
registry = PathwayRegistry.get_instance()

# Filters
col1, col2 = st.columns(2)
with col1:
    pathway_filter = st.selectbox(
        "Filter by pathway",
        ["All"] + sorted(set(s.pathway for s in scenarios)),
    )
with col2:
    compliance_filter = st.selectbox(
        "Filter by type",
        ["All", "Compliant", "Non-compliant"],
    )

filtered = scenarios
if pathway_filter != "All":
    filtered = [s for s in filtered if s.pathway == pathway_filter]
if compliance_filter == "Compliant":
    filtered = [s for s in filtered if s.is_compliant_scenario]
elif compliance_filter == "Non-compliant":
    filtered = [s for s in filtered if not s.is_compliant_scenario]

st.write(f"Showing {len(filtered)} of {len(scenarios)} scenarios")

# Scenario table
scenario_names = {s.scenario_id: f"{s.scenario_name} ({s.pathway})" for s in filtered}
if not scenario_names:
    st.info("No scenarios match the current filters.")
    st.stop()

selected_id = st.selectbox("Select scenario", list(scenario_names.keys()),
                           format_func=lambda x: scenario_names[x])

scenario = next(s for s in filtered if s.scenario_id == selected_id)

# Display scenario info
col_a, col_b, col_c = st.columns(3)
col_a.metric("Events", len(scenario.events))
col_b.metric("Expected Deviations", len(scenario.expected_deviations))
col_c.metric("Compliant?", "Yes" if scenario.is_compliant_scenario else "No")

if scenario.expected_deviations:
    with st.expander("Expected Deviations"):
        for ed in scenario.expected_deviations:
            st.write(
                f"- **{ed.deviation_type.value}** "
                f"(severity {ed.severity_min:.1f}-{ed.severity_max:.1f}): {ed.description}"
            )

# Run button
if st.button("Run Scenario", type="primary"):
    with st.spinner(f"Running '{scenario.scenario_name}'..."):
        pathway = registry.get(scenario.pathway)
        journey = scenario.build_journey()

        coordinator = PipelineCoordinator(skip_explanation=True)
        result = coordinator.run(PipelineInput(
            pathway=pathway,
            journey=journey,
            patient_conditions=scenario.patient_conditions or None,
        ))

    if not result.success:
        st.error(f"Failed: {result.error}")
        st.stop()

    # Store for visualization
    st.session_state["last_result"] = result
    st.session_state["last_pathway"] = pathway
    st.session_state["last_journey"] = journey

    report = result.report
    score = report.overall_compliance_score

    st.subheader("Results")
    rc1, rc2, rc3 = st.columns(3)
    rc1.metric("Compliance Score", f"{score:.0%}")
    rc2.metric("Deviations Found", len(report.deviations))
    rc3.metric("Expected", len(scenario.expected_deviations))

    st.info(report.summary)

    if report.deviations:
        for d in sorted(report.deviations, key=lambda x: x.severity, reverse=True):
            with st.expander(
                f"**{d.deviation_type.value.replace('_', ' ').title()}** — "
                f"Severity: {d.severity:.2f}"
            ):
                st.write(d.explanation)
                if d.causal_factors:
                    for f in d.causal_factors:
                        st.write(f"- {f}")
    else:
        st.success("No deviations detected — fully compliant.")
