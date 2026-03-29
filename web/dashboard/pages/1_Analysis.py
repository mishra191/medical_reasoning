"""Analysis page — run deviation detection on patient events."""

import json

import streamlit as st
from dotenv import load_dotenv
load_dotenv()

from agents.coordinator import PipelineCoordinator, PipelineInput
from pathways.pathway_registry import PathwayRegistry

st.header("Deviation Analysis")

registry = PathwayRegistry.get_instance()
pathway_ids = registry.list_pathways()

col1, col2 = st.columns([1, 1])

with col1:
    pathway_id = st.selectbox("Select Pathway", pathway_ids)

with col2:
    input_mode = st.radio("Input Mode", ["JSON Events", "Clinical Notes (LLM)"], horizontal=True)

if input_mode == "JSON Events":
    sample = json.dumps({
        "patient_id": "P-1001",
        "events": [
            {
                "event_id": "e1",
                "event_type": "assessment",
                "snomed_code": "301001",
                "description": "Sepsis screening assessment",
                "timestamp": "2025-01-15T08:00:00",
                "metadata": {},
            },
            {
                "event_id": "e2",
                "event_type": "lab_order",
                "snomed_code": "301004",
                "description": "Serum lactate measurement",
                "timestamp": "2025-01-15T08:05:00",
                "metadata": {"value": 4.2, "unit": "mmol/L"},
            },
        ],
    }, indent=2)
    raw_input = st.text_area("Paste JSON patient data", value=sample, height=300)
else:
    raw_input = st.text_area(
        "Paste clinical notes",
        value="Patient presented to ED at 08:00 with fever 39.2C and tachycardia...",
        height=200,
    )

patient_conditions = st.text_input(
    "Patient conditions (comma-separated)",
    placeholder="e.g., Sepsis, CKD",
)
conditions_list = [c.strip() for c in patient_conditions.split(",") if c.strip()] or None

if st.button("Run Analysis", type="primary"):
    with st.spinner("Running deviation detection pipeline..."):
        coordinator = PipelineCoordinator(skip_explanation=True)

        pathway = registry.get(pathway_id)
        if pathway is None:
            st.error(f"Pathway '{pathway_id}' not found")
            st.stop()

        if input_mode == "JSON Events":
            try:
                data = json.loads(raw_input)
            except json.JSONDecodeError as e:
                st.error(f"Invalid JSON: {e}")
                st.stop()

            journey_input = {
                "patient_id": data.get("patient_id", "unknown"),
                "pathway_id": pathway_id,
                "events": data.get("events", []),
            }
        else:
            journey_input = raw_input

        result = coordinator.run(PipelineInput(
            pathway=pathway,
            journey=journey_input,
            patient_conditions=conditions_list,
        ))

    if not result.success:
        st.error(f"Analysis failed: {result.error}")
        st.stop()

    # Store result in session for visualization page
    st.session_state["last_result"] = result
    st.session_state["last_pathway"] = pathway
    ehr_agent = result.agent_results.get("ehr_ingestion")
    if ehr_agent and ehr_agent.success:
        st.session_state["last_journey"] = ehr_agent.data

    report = result.report

    # Compliance score
    score = report.overall_compliance_score
    col_a, col_b, col_c = st.columns(3)
    col_a.metric("Compliance Score", f"{score:.0%}")
    col_b.metric("Deviations", len(report.deviations))
    col_c.metric(
        "Critical",
        sum(1 for d in report.deviations if d.severity >= 0.8),
    )

    # Summary
    st.info(report.summary)

    # Deviations table
    if report.deviations:
        st.subheader("Detected Deviations")
        for d in sorted(report.deviations, key=lambda x: x.severity, reverse=True):
            severity_color = "red" if d.severity >= 0.8 else "orange" if d.severity >= 0.5 else "green"
            with st.expander(
                f"**{d.deviation_type.value.replace('_', ' ').title()}** — "
                f"Severity: {d.severity:.2f}"
            ):
                st.write(d.explanation)
                if d.causal_factors:
                    st.write("**Causal factors:**")
                    for f in d.causal_factors:
                        st.write(f"- {f}")
                if d.evidence:
                    st.json(d.evidence)
    else:
        st.success("No deviations detected — patient journey is fully compliant.")
