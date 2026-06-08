"""Patient Explorer & Deviation Analysis — the main analysis page.

This is where the real work happens:
1. Browse patients loaded via MIMIC Ingestion (Page 3)
2. Pick a pathway loaded via Pathway Manager (Page 2)
3. Run deviation analysis
4. View results with full visualizations
"""

import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from dotenv import load_dotenv
load_dotenv()

import matplotlib
matplotlib.use("Agg")

import streamlit as st

st.set_page_config(page_title="Patient Explorer & Analysis", layout="wide")
st.title("Patient Explorer & Deviation Analysis")

st.markdown("""
**This is the main analysis page.** Load pathways via Page 2, load patients via Page 3, then compare here.

**Flow:** Select patient → Select pathway → Run analysis → View deviations + visualizations
""")

# Check Neo4j
try:
    from knowledge_graph.neo4j_connection import Neo4jConnection, NEO4J_AVAILABLE
    if not NEO4J_AVAILABLE:
        st.warning("Neo4j driver not installed.")
        st.stop()

    conn = Neo4jConnection()
    health = conn.health_check()
    if health["status"] != "healthy":
        st.warning("Neo4j not connected. Start with: `docker-compose up neo4j`")
        st.stop()
except Exception as e:
    st.error(f"Neo4j error: {e}")
    st.stop()

# ── STEP 1: Browse & Select Patient ──
st.header("Step 1: Select Patient")

with conn.get_session() as session:
    result = session.run("""
        MATCH (m:PatientJourneyMeta)
        OPTIONAL MATCH (e:ClinicalEvent {graph_id: m.graph_id})
        RETURN m.patient_id AS patient_id, m.pathway_id AS pathway,
               count(e) AS event_count
        ORDER BY m.patient_id
    """)
    patients = [dict(rec) for rec in result]

if not patients:
    st.warning("No patient journeys in Neo4j.")
    st.markdown("""
    **Load patients first:**
    - **Page 3 (MIMIC Ingestion)** — bulk ingest from discharge notes
    - **Home page** — click "Initialize Neo4j" for demo data
    """)
    st.stop()

# Filters
col1, col2 = st.columns(2)
with col1:
    pathways_in_data = sorted(set(p["pathway"] for p in patients if p["pathway"]))
    pathway_filter = st.selectbox("Filter by pathway", ["All"] + pathways_in_data)
with col2:
    search = st.text_input("Search patient ID", placeholder="e.g., mimic_50001")

filtered = patients
if pathway_filter != "All":
    filtered = [p for p in filtered if p["pathway"] == pathway_filter]
if search:
    filtered = [p for p in filtered if search.lower() in str(p["patient_id"]).lower()]

st.caption(f"Showing {len(filtered)} of {len(patients)} patients")

patient_data = []
for p in filtered:
    patient_data.append({
        "Patient ID": p["patient_id"],
        "Pathway": p["pathway"] or "N/A",
        "Events": p["event_count"],
    })
st.dataframe(patient_data, use_container_width=True)

# Select patient
patient_options = {p["patient_id"]: p for p in filtered}
if not patient_options:
    st.stop()

selected_pid = st.selectbox("Select patient for analysis", list(patient_options.keys()))
selected = patient_options[selected_pid]

# Load journey
from knowledge_graph.neo4j_patient_journey_graph import Neo4jPatientJourneyGraph

neo4j_journey = Neo4jPatientJourneyGraph(patient_id=selected_pid)
journey_mem = neo4j_journey.load_to_memory()
events = journey_mem.get_events()

col_a, col_b, col_c = st.columns(3)
col_a.metric("Events", len(events))
col_b.metric("Edges", journey_mem.edge_count())
col_c.metric("Data Pathway", selected["pathway"] or "N/A")

# Events table
with st.expander(f"Patient Events ({len(events)} events)", expanded=False):
    sorted_events = sorted(events, key=lambda e: str(e.timestamp or ""))
    event_table = []
    for e in sorted_events:
        event_table.append({
            "Type": e.event_type.value,
            "Description": e.description[:60],
            "SNOMED": e.snomed_code or "N/A",
            "Timestamp": str(e.timestamp)[:19] if e.timestamp else "N/A",
            "Source": e.metadata.get("source", ""),
        })
    st.dataframe(event_table, use_container_width=True)

# Patient timeline
with st.expander("Patient Timeline", expanded=False):
    try:
        from visualization.timeline_view import render_timeline
        buf = io.BytesIO()
        render_timeline(journey_mem, output_path=buf)
        buf.seek(0)
        st.image(buf, caption="Patient Event Timeline", use_column_width=True)
    except Exception as e:
        st.warning(f"Timeline error: {e}")

st.divider()

# ── STEP 2: Select Pathway ──
st.header("Step 2: Pathway to Compare Against")

from pathways.pathway_registry import PathwayRegistry

registry = PathwayRegistry.get_instance()
pw_ids = registry.list_pathways()

# Auto-lock pathway if patient has a known pathway
patient_pathway = selected.get("pathway")
if patient_pathway and patient_pathway in pw_ids:
    analyze_pathway_id = patient_pathway
    st.write(f"**Pathway:** `{analyze_pathway_id}` (auto-detected from patient data — not editable)")
    st.caption(
        f"This patient was ingested as a `{patient_pathway}` patient. "
        f"The pathway is locked to prevent incorrect comparisons."
    )
else:
    analyze_pathway_id = st.selectbox(
        "Select pathway (no pathway associated with this patient)",
        pw_ids,
        key="analyze_pw",
    )

pathway = registry.get(analyze_pathway_id)
if pathway:
    with st.expander(f"Pathway: {getattr(pathway, 'pathway_name', analyze_pathway_id)} ({pathway.node_count()} steps)", expanded=False):
        pw_events = pathway.topological_sort()
        pw_data = []
        for i, e in enumerate(pw_events):
            pw_data.append({
                "Order": i + 1,
                "Type": e.event_type.value,
                "Description": e.description[:60],
                "SNOMED": e.snomed_code or "N/A",
            })
        st.dataframe(pw_data, use_container_width=True)

        constraints = pathway.get_temporal_constraints()
        if constraints:
            st.write(f"**{len(constraints)} temporal constraints** (e.g., antibiotics within 60 min)")

patient_conditions = st.text_input(
    "Patient conditions (optional, comma-separated)",
    placeholder="e.g., Sepsis, CKD, Diabetes",
)
conditions_list = [c.strip() for c in patient_conditions.split(",") if c.strip()] or None

st.divider()

# ── STEP 3: Run Deviation Analysis ──
st.header("Step 3: Run Deviation Analysis")

st.markdown(f"""
Comparing **{selected_pid}** ({len(events)} events) against **{analyze_pathway_id}** pathway ({pathway.node_count()} steps).

The deterministic reasoning engine will check:
- Graph alignment (SNOMED subsumption)
- Temporal constraints (Allen's interval algebra)
- Contraindications (OWL ontology)
- 48 forward-chaining clinical rules
""")

if st.button("Run Analysis", type="primary"):
    with st.spinner("Running deterministic reasoning engine..."):
        from agents.coordinator import PipelineCoordinator, PipelineInput

        coordinator = PipelineCoordinator(skip_explanation=True)
        result = coordinator.run(PipelineInput(
            pathway=pathway,
            journey=journey_mem,
            patient_conditions=conditions_list,
        ))

    if not result.success:
        st.error(f"Analysis failed: {result.error}")
        st.stop()

    report = result.report
    st.session_state["last_result"] = result
    st.session_state["last_pathway"] = pathway
    st.session_state["last_journey"] = journey_mem

    st.divider()

    # ── STEP 4: Results Dashboard ──
    st.header("Step 4: Analysis Results")

    # Top-level metrics
    score = report.overall_compliance_score
    col_r1, col_r2, col_r3, col_r4 = st.columns(4)
    col_r1.metric("Compliance Score", f"{score:.0%}")
    col_r2.metric("Total Deviations", len(report.deviations))
    col_r3.metric("Critical (severity >= 0.8)", sum(1 for d in report.deviations if d.severity >= 0.8))
    col_r4.metric("Patient", selected_pid)

    st.info(report.summary)

    # Rule engine telemetry
    rules_loaded = report.metadata.get("rules_loaded", 0)
    rules_fired = report.metadata.get("rules_fired", 0)
    if rules_loaded > 0:
        st.caption(f"Forward-chaining rule engine: **{rules_fired}/{rules_loaded}** rules fired during analysis")

    # ── TABBED REPORT VIEW ──
    tab_journey, tab_pathway, tab_deviations, tab_rules, tab_comparison, tab_timeline, tab_report = st.tabs([
        "Patient Journey",
        "Expected Pathway",
        "Deviations",
        f"Rules Fired ({rules_fired})",
        "Side-by-Side Comparison",
        "Timeline",
        "Full Report (HTML)",
    ])

    # ── TAB 1: Original Patient Journey ──
    with tab_journey:
        st.subheader(f"Patient Journey: {selected_pid}")
        st.markdown("**What actually happened** — the patient's real clinical events.")

        j_events = journey_mem.get_events()
        col1, col2, col3 = st.columns(3)
        col1.metric("Total Events", len(j_events))
        col2.metric("Edges", journey_mem.edge_count())
        col3.metric("Source", selected.get("pathway", "N/A"))

        # Events by type
        type_counts = {}
        for e in j_events:
            t = e.event_type.value
            type_counts[t] = type_counts.get(t, 0) + 1
        if type_counts:
            st.write("**Event type breakdown:**")
            type_cols = st.columns(min(len(type_counts), 6))
            for i, (etype, cnt) in enumerate(sorted(type_counts.items(), key=lambda x: -x[1])):
                type_cols[i % len(type_cols)].metric(etype, cnt)

        # Full events table
        st.write("**All patient events (chronological):**")
        j_sorted = sorted(j_events, key=lambda e: str(e.timestamp or ""))
        j_data = []
        for e in j_sorted:
            j_data.append({
                "Time": str(e.timestamp)[:19] if e.timestamp else "N/A",
                "Type": e.event_type.value,
                "Description": e.description[:70],
                "SNOMED": e.snomed_code or "N/A",
                "ICD-10": e.icd10_code or "N/A",
                "Source": e.metadata.get("source", ""),
            })
        st.dataframe(j_data, use_container_width=True)

        # Journey graph
        try:
            from visualization.timeline_view import render_timeline
            buf_j = io.BytesIO()
            render_timeline(journey_mem, output_path=buf_j)
            buf_j.seek(0)
            st.image(buf_j, caption="Patient Event Timeline", use_column_width=True)
        except Exception:
            pass

    # ── TAB 2: Expected Pathway ──
    with tab_pathway:
        pw_name = getattr(pathway, "pathway_name", analyze_pathway_id)
        st.subheader(f"Expected Pathway: {pw_name}")
        st.markdown("**What should have happened** — the clinical guideline steps and timing.")

        pw_events = pathway.topological_sort()
        pw_constraints = pathway.get_temporal_constraints()

        col1, col2, col3 = st.columns(3)
        col1.metric("Steps", len(pw_events))
        col2.metric("Edges", pathway.edge_count())
        col3.metric("Temporal Constraints", len(pw_constraints))

        # Steps table
        st.write("**Pathway steps (in order):**")
        pw_data = []
        for i, e in enumerate(pw_events):
            pw_data.append({
                "Order": i + 1,
                "ID": e.event_id,
                "Type": e.event_type.value,
                "Description": e.description,
                "SNOMED": e.snomed_code or "N/A",
            })
        st.dataframe(pw_data, use_container_width=True)

        # Temporal constraints
        if pw_constraints:
            st.write("**Timing rules:**")
            tc_data = []
            for c in pw_constraints:
                tc_data.append({
                    "From": c.source_event_id,
                    "To": c.target_event_id,
                    "Relation": c.relation.value,
                    "Max Minutes": c.max_duration_minutes or "No limit",
                    "Mandatory": c.is_mandatory,
                })
            st.dataframe(tc_data, use_container_width=True)

        # Pathway graph
        try:
            from visualization.pathway_visualizer import render_pathway
            buf_pw = io.BytesIO()
            render_pathway(pathway, output_path=buf_pw)
            buf_pw.seek(0)
            st.image(buf_pw, caption=f"{pw_name} — Pathway Graph", use_column_width=True)
        except Exception:
            pass

    # ── TAB 3: Deviations ──
    with tab_deviations:
        st.subheader(f"Deviations ({len(report.deviations)} found)")
        st.markdown("**Where the patient's care deviated from the guideline.**")

        if report.deviations:
            # Deviation type breakdown
            dev_types = {}
            for d in report.deviations:
                t = d.deviation_type.value.replace("_", " ").title()
                dev_types[t] = dev_types.get(t, 0) + 1
            dev_cols = st.columns(min(len(dev_types), 5))
            for i, (dtype, cnt) in enumerate(sorted(dev_types.items(), key=lambda x: -x[1])):
                dev_cols[i % len(dev_cols)].metric(dtype, cnt)

            # Summary table
            st.write("**All deviations (sorted by severity):**")
            dev_summary = []
            for d in sorted(report.deviations, key=lambda x: x.severity, reverse=True):
                dev_summary.append({
                    "Severity": f"{d.severity:.2f}",
                    "Type": d.deviation_type.value.replace("_", " ").title(),
                    "Explanation": d.explanation[:80],
                    "Expected": d.expected_event.description[:40] if d.expected_event else "N/A",
                    "Actual": d.actual_event.description[:40] if d.actual_event else "N/A",
                })
            st.dataframe(dev_summary, use_container_width=True)

            # Detail cards
            st.write("**Detailed deviation analysis:**")
            for d in sorted(report.deviations, key=lambda x: x.severity, reverse=True):
                severity_icon = "!!!" if d.severity >= 0.8 else "!!" if d.severity >= 0.5 else "!"
                with st.expander(
                    f"{severity_icon} **{d.deviation_type.value.replace('_', ' ').title()}** "
                    f"— Severity: {d.severity:.2f}"
                ):
                    st.write(d.explanation)

                    col_exp, col_act = st.columns(2)
                    with col_exp:
                        if d.expected_event:
                            st.write("**Expected (from pathway):**")
                            st.write(f"- {d.expected_event.description}")
                            st.write(f"- Type: {d.expected_event.event_type.value}")
                            st.write(f"- SNOMED: {d.expected_event.snomed_code or 'N/A'}")
                        else:
                            st.write("**Expected:** N/A")
                    with col_act:
                        if d.actual_event:
                            st.write("**Actual (from patient):**")
                            st.write(f"- {d.actual_event.description}")
                            st.write(f"- Type: {d.actual_event.event_type.value}")
                            st.write(f"- Time: {d.actual_event.timestamp or 'N/A'}")
                        else:
                            st.write("**Actual:** Not performed")

                    if d.temporal_constraint_violated:
                        tc = d.temporal_constraint_violated
                        st.write(f"**Temporal violation:** {tc.source_event_id} → {tc.target_event_id}, "
                                 f"max {tc.max_duration_minutes} min, relation: {tc.relation.value}")

                    if d.causal_factors:
                        st.write("**Causal factors:**")
                        for f in d.causal_factors:
                            st.write(f"- {f}")

                    if d.evidence:
                        st.json(d.evidence)
        else:
            st.success("No deviations — fully compliant!")

    # ── TAB 4: Rules Fired ──
    with tab_rules:
        st.subheader("Forward-Chaining Rule Engine")
        st.markdown(
            f"**{report.metadata.get('rules_loaded', 0)}** clinical rules loaded — "
            f"**{report.metadata.get('rules_fired', 0)}** fired during this analysis."
        )
        st.caption(
            "Rules are deterministic clinical logic (no LLM). When a rule's conditions match the patient journey, "
            "it fires and may produce a new fact or deviation."
        )

        firings = report.metadata.get("rule_firings", [])
        if firings:
            # Summary table
            firing_summary = [{
                "Rule": f["rule_name"],
                "Matched Facts": len(f.get("matched_facts", [])),
                "Produced Facts": len(f.get("produced_facts", [])),
            } for f in firings]
            st.dataframe(firing_summary, use_container_width=True)

            # Detail per firing
            for f in firings:
                with st.expander(f"**{f['rule_name']}**"):
                    st.write("**Matched facts (input):**")
                    for mf in f.get("matched_facts", []):
                        st.write(f"- `{mf['type']}`: {mf['attributes']}")

                    st.write("**Produced facts (output):**")
                    for pf in f.get("produced_facts", []):
                        st.write(f"- `{pf['type']}`: {pf['attributes']}")
        else:
            st.info("No rules fired during this analysis. The rule engine evaluated all loaded rules but none of their conditions matched.")

    # ── TAB 5: Side-by-Side Comparison ──
    with tab_comparison:
        st.subheader("Pathway vs Patient Journey")
        st.markdown("**Left:** What the guideline says. **Right:** What the patient received.")

        try:
            from visualization.pathway_visualizer import render_comparison
            buf_cmp = io.BytesIO()
            render_comparison(pathway, journey_mem, output_path=buf_cmp)
            buf_cmp.seek(0)
            st.image(buf_cmp, caption="Expected Pathway (left) vs Actual Journey (right)", use_column_width=True)
        except Exception as e:
            st.warning(f"Comparison error: {e}")

        # Side-by-side tables
        col_left, col_right = st.columns(2)
        with col_left:
            st.write(f"**Expected Pathway** ({pathway.node_count()} steps)")
            for i, e in enumerate(pathway.topological_sort()):
                st.write(f"{i+1}. [{e.event_type.value}] {e.description[:50]}")
        with col_right:
            st.write(f"**Patient Journey** ({journey_mem.node_count()} events)")
            for e in sorted(journey_mem.get_events(), key=lambda x: str(x.timestamp or "")):
                ts = str(e.timestamp)[:16] if e.timestamp else "?"
                st.write(f"- {ts} [{e.event_type.value}] {e.description[:50]}")

    # ── TAB 5: Timeline with Deviations ──
    with tab_timeline:
        st.subheader("Patient Timeline with Deviations")
        st.markdown("Events plotted on a time axis. Deviations highlighted.")

        try:
            from visualization.timeline_view import render_timeline
            buf_tl = io.BytesIO()
            render_timeline(journey_mem, deviations=report.deviations, output_path=buf_tl)
            buf_tl.seek(0)
            st.image(buf_tl, caption="Timeline with Deviations Highlighted", use_column_width=True)
        except Exception as e:
            st.warning(f"Timeline error: {e}")

    # ── TAB 6: Full HTML Report ──
    with tab_report:
        st.subheader("Exportable Report")
        st.markdown("Full deviation report in HTML format. Can be downloaded or printed.")

        try:
            from visualization.deviation_report import generate_html_report
            import streamlit.components.v1 as components
            html = generate_html_report(report)
            components.html(html, height=800, scrolling=True)

            st.download_button(
                label="Download HTML Report",
                data=html,
                file_name=f"deviation_report_{selected_pid}_{analyze_pathway_id}.html",
                mime="text/html",
            )
        except Exception as e:
            st.warning(f"Report error: {e}")

        # JSON export
        try:
            import json
            report_json = report.model_dump_json(indent=2)
            st.download_button(
                label="Download JSON Report",
                data=report_json,
                file_name=f"deviation_report_{selected_pid}_{analyze_pathway_id}.json",
                mime="application/json",
            )
        except Exception:
            pass
