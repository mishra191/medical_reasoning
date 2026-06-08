"""Quick Analysis — ad-hoc tool for one-off clinical note or JSON analysis.

For the main workflow (real data), use:
  Page 2 (Pathway Manager) → load pathways from internet
  Page 3 (MIMIC Ingestion) → load patient journeys from discharge notes
  Page 4 (Patient Explorer) → pick patient + pathway → run deviation analysis
"""

import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from dotenv import load_dotenv
load_dotenv()

import streamlit as st

st.set_page_config(page_title="Quick Analysis", layout="wide")
st.title("Quick Analysis")

st.info(
    "This is an **ad-hoc tool** for quick testing. Paste a clinical note or JSON events and get instant results. "
    "For the main workflow with real data, use: "
    "**Page 2** (load pathways) → **Page 3** (load patients) → **Page 4** (analyze deviations)."
)

from agents.coordinator import PipelineCoordinator, PipelineInput
from pathways.pathway_registry import PathwayRegistry

registry = PathwayRegistry.get_instance()
pathway_ids = registry.list_pathways()

# ============================================================
# STEP 1: Choose Input
# ============================================================
st.header("Step 1: Patient Data")

input_mode = st.radio(
    "Input source",
    ["Clinical Notes (Unstructured)", "JSON Events (Structured)", "Load from Neo4j"],
    horizontal=True,
)

raw_input = None
patient_id = "unknown"

if input_mode == "Clinical Notes (Unstructured)":
    patient_id = st.text_input("Patient ID", value="patient_001")

    # Load real clinical note samples
    sample_text = ""
    try:
        import json as _json
        from pathlib import Path as _Path
        samples_path = _Path(__file__).resolve().parent.parent.parent.parent / "agents" / "ingestion" / "data" / "real_clinical_samples.json"
        with open(samples_path) as _f:
            real_samples = _json.load(_f)

        # Build sample options
        sample_options = {"(empty — paste your own)": ""}
        for pathway, notes in real_samples.items():
            for note in notes:
                label = f"[{pathway.upper()}] {note['name']} ({note['length']:,} chars) — REAL clinical note from MT Samples"
                sample_options[label] = note["text"]

        selected_sample = st.selectbox("Load a real clinical note sample", list(sample_options.keys()))
        sample_text = sample_options[selected_sample]
        if sample_text:
            st.caption("Source: MT Samples (mtsamples.com) — real de-identified clinical transcriptions")
    except Exception:
        pass

    raw_input = st.text_area(
        "Clinical notes",
        value=sample_text,
        height=300 if sample_text else 250,
        placeholder="History of Present Illness:\nPatient is a 65-year-old male presenting with fever...",
    )
    use_pipeline = st.checkbox("Use multi-agent ingestion pipeline (recommended)", value=True)

elif input_mode == "JSON Events (Structured)":
    sample = json.dumps({
        "patient_id": "P-1001",
        "events": [
            {"event_id": "e1", "event_type": "assessment", "snomed_code": "301001",
             "description": "Sepsis screening", "timestamp": "2025-01-15T08:00:00", "metadata": {}},
            {"event_id": "e2", "event_type": "lab_order", "snomed_code": "301004",
             "description": "Serum lactate", "timestamp": "2025-01-15T08:05:00",
             "metadata": {"value": 4.2, "unit": "mmol/L"}},
            {"event_id": "e3", "event_type": "medication_administration", "snomed_code": "401003",
             "description": "Broad-spectrum antibiotics IV", "timestamp": "2025-01-15T08:25:00", "metadata": {}},
        ],
    }, indent=2)
    raw_input = st.text_area("Paste JSON patient events", value=sample, height=300)
    use_pipeline = False

else:  # Load from Neo4j
    use_pipeline = False
    try:
        from knowledge_graph.neo4j_connection import Neo4jConnection, NEO4J_AVAILABLE
        if NEO4J_AVAILABLE:
            conn = Neo4jConnection()
            if conn.health_check()["status"] == "healthy":
                with conn.get_session() as session:
                    result = session.run(
                        "MATCH (m:PatientJourneyMeta) RETURN m.patient_id AS pid, m.pathway_id AS pw"
                    )
                    patients = [(rec["pid"], rec["pw"]) for rec in result]

                if patients:
                    patient_options = {f"{pid} ({pw or 'no pathway'})": pid for pid, pw in patients}
                    selected = st.selectbox("Select patient journey", list(patient_options.keys()))
                    patient_id = patient_options[selected]

                    # Load the journey
                    from knowledge_graph.neo4j_patient_journey_graph import Neo4jPatientJourneyGraph
                    neo4j_journey = Neo4jPatientJourneyGraph(patient_id=patient_id)
                    journey_graph = neo4j_journey.load_to_memory()
                    st.session_state["loaded_journey"] = journey_graph
                    st.success(f"Loaded {journey_graph.node_count()} events, {journey_graph.edge_count()} edges")

                    # Show events
                    events = journey_graph.get_events()
                    if events:
                        event_data = []
                        for e in sorted(events, key=lambda x: str(x.timestamp or "")):
                            event_data.append({
                                "ID": e.event_id, "Type": e.event_type.value,
                                "Description": e.description[:50],
                                "SNOMED": e.snomed_code or "N/A",
                                "Timestamp": str(e.timestamp) if e.timestamp else "N/A",
                            })
                        st.dataframe(event_data, use_container_width=True)
                else:
                    st.warning("No patient journeys stored in Neo4j. Initialize Neo4j from the home page.")
            else:
                st.warning("Neo4j not connected. Start with: docker-compose up neo4j")
        else:
            st.warning("Neo4j driver not installed.")
    except Exception as e:
        st.error(f"Error loading from Neo4j: {e}")

st.divider()

# ============================================================
# STEP 2: Ingestion Pipeline — stage by stage
# ============================================================
if input_mode == "Clinical Notes (Unstructured)" and raw_input:
    st.header("Step 2: 6-Agent Ingestion Pipeline")
    st.markdown("Each agent runs separately — inspect the output before proceeding to the next.")

    from agents.llm_client import LLMClient
    _llm = LLMClient()

    if not _llm.available:
        st.error("LLM not available. Set ANTHROPIC_API_KEY environment variable.")

    # ── Agent 1: Section Parser ──
    st.subheader("Agent 1: Section Parser")
    st.caption("Identifies sections in the clinical note (HPI, Labs, Medications, etc.) using regex patterns + LLM fallback.")

    if st.button("Run Section Parser", type="primary", key="btn_a1"):
        with st.spinner("Parsing sections..."):
            from agents.ingestion.section_parser_agent import SectionParserAgent
            agent = SectionParserAgent(llm_client=_llm)
            result = agent.execute(raw_input)
            if result.success:
                st.session_state["qa_sections"] = result.data
                st.success(f"Found {len(result.data)} sections")
            else:
                st.error(f"Failed: {result.error}")

    if "qa_sections" in st.session_state:
        sections = st.session_state["qa_sections"]
        for s in sections:
            with st.expander(f"[{s.section_type.value}] — {len(s.text)} chars"):
                st.text(s.text[:1000])
                if len(s.text) > 1000:
                    st.caption(f"... +{len(s.text) - 1000} more chars")

        st.divider()

        # ── Agent 2: Clinical NER ──
        st.subheader("Agent 2: Clinical NER (Named Entity Recognition)")
        st.caption("LLM extracts clinical entities: medications, conditions, procedures, lab tests, vital signs.")

        if st.button("Run NER", type="primary", key="btn_a2"):
            with st.spinner("Extracting entities (LLM)..."):
                from agents.ingestion.clinical_ner_agent import ClinicalNERAgent
                agent = ClinicalNERAgent(llm_client=_llm)
                result = agent.execute(sections)
                if result.success:
                    st.session_state["qa_entities"] = result.data
                    st.success(f"Extracted {len(result.data)} entities")
                else:
                    st.error(f"Failed: {result.error}")

    if "qa_entities" in st.session_state:
        entities = st.session_state["qa_entities"]
        # Group by type
        by_type = {}
        for e in entities:
            by_type.setdefault(e.entity_type.value, []).append(e)
        type_cols = st.columns(min(len(by_type), 5))
        for i, (etype, ents) in enumerate(sorted(by_type.items(), key=lambda x: -len(x[1]))):
            type_cols[i % len(type_cols)].metric(etype, len(ents))

        ent_data = []
        for e in entities:
            ent_data.append({
                "Text": e.text[:50],
                "Type": e.entity_type.value,
                "Section": e.section.value,
                "Confidence": f"{e.confidence:.2f}",
            })
        st.dataframe(ent_data, use_container_width=True)

        st.divider()

        # ── Agent 3: Negation Detection ──
        st.subheader("Agent 3: Negation Detection")
        st.caption("NegEx rules (18 patterns) + LLM fallback. Marks negated entities: 'no fever', 'denies pain'.")

        if st.button("Run Negation Detection", type="primary", key="btn_a3"):
            with st.spinner("Detecting negation..."):
                from agents.ingestion.negation_detection_agent import NegationDetectionAgent
                agent = NegationDetectionAgent(llm_client=_llm)
                result = agent.execute({"entities": entities, "text": raw_input})
                if result.success:
                    st.session_state["qa_entities_neg"] = result.data
                    negated_count = sum(1 for e in result.data if e.negated)
                    st.success(f"Done. {negated_count} entities negated out of {len(result.data)}")
                else:
                    st.error(f"Failed: {result.error}")

    if "qa_entities_neg" in st.session_state:
        entities_neg = st.session_state["qa_entities_neg"]
        negated = [e for e in entities_neg if e.negated]
        affirmed = [e for e in entities_neg if not e.negated]

        col1, col2 = st.columns(2)
        col1.metric("Affirmed (kept)", len(affirmed))
        col2.metric("Negated (excluded)", len(negated))

        if negated:
            with st.expander(f"Negated entities ({len(negated)})"):
                for e in negated:
                    st.write(f"- ~~{e.text}~~ [{e.entity_type.value}]")

        st.divider()

        # ── Agent 4: Temporal Extraction ──
        st.subheader("Agent 4: Temporal Extraction")
        st.caption("LLM resolves dates and relative times: '2 hours after admission', 'POD 1', 'at 08:45'.")

        if st.button("Run Temporal Extraction", type="primary", key="btn_a4"):
            with st.spinner("Extracting temporal info (LLM)..."):
                from agents.ingestion.temporal_extraction_agent import TemporalExtractionAgent
                agent = TemporalExtractionAgent(llm_client=_llm)
                result = agent.execute({
                    "entities": entities_neg,
                    "text": raw_input,
                })
                if result.success:
                    st.session_state["qa_anchors"] = result.data
                    st.success(f"Found {len(result.data)} temporal anchors")
                else:
                    st.error(f"Failed: {result.error}")

    if "qa_anchors" in st.session_state:
        anchors = st.session_state["qa_anchors"]
        if anchors:
            anchor_data = []
            for a in anchors:
                anchor_data.append({
                    "Entity": a.entity_ref[:40],
                    "Absolute Time": str(a.absolute_time)[:19] if a.absolute_time else "N/A",
                    "Relative": a.relative_expression or "N/A",
                    "Reference": a.reference_point or "N/A",
                    "Confidence": f"{a.confidence:.2f}",
                })
            st.dataframe(anchor_data, use_container_width=True)
        else:
            st.info("No temporal anchors found.")

        st.divider()

        # ── Agent 5: Code Mapping ──
        st.subheader("Agent 5: SNOMED/ICD-10 Code Mapping")
        st.caption("Deterministic lookup first (exact → fuzzy), LLM fallback for unmapped entities.")

        if st.button("Run Code Mapping", type="primary", key="btn_a5"):
            with st.spinner("Mapping codes..."):
                from agents.ingestion.code_mapping_agent import CodeMappingAgent
                entities_for_coding = [e for e in st.session_state["qa_entities_neg"] if not e.negated]
                agent = CodeMappingAgent(llm_client=_llm)
                result = agent.execute(entities_for_coding)
                if result.success:
                    st.session_state["qa_coded"] = result.data
                    exact = sum(1 for c in result.data if c.code_confidence >= 1.0)
                    fuzzy = sum(1 for c in result.data if 0.8 <= c.code_confidence < 1.0)
                    llm_mapped = sum(1 for c in result.data if 0.5 <= c.code_confidence < 0.8)
                    unmapped = sum(1 for c in result.data if c.code_confidence < 0.5)
                    st.success(f"Mapped {len(result.data)} entities: {exact} exact, {fuzzy} fuzzy, {llm_mapped} LLM, {unmapped} unmapped")
                else:
                    st.error(f"Failed: {result.error}")

    if "qa_coded" in st.session_state:
        coded = st.session_state["qa_coded"]
        code_data = []
        for c in coded:
            method = "exact" if c.code_confidence >= 1.0 else "fuzzy" if c.code_confidence >= 0.85 else "LLM" if c.code_confidence >= 0.5 else "unmapped"
            code_data.append({
                "Entity": c.text[:40],
                "Type": c.entity_type.value,
                "SNOMED": c.snomed_code or "N/A",
                "ICD-10": c.icd10_code or "N/A",
                "Method": method,
                "Confidence": f"{c.code_confidence:.2f}",
            })
        st.dataframe(code_data, use_container_width=True)

        st.divider()

        # ── Agent 6: Event Assembly ──
        st.subheader("Agent 6: Event Assembly (deterministic)")
        st.caption("No LLM. Combines coded entities + temporal anchors → clinical events with confidence scores.")

        if st.button("Run Event Assembly", type="primary", key="btn_a6"):
            from agents.ingestion.event_assembly_agent import EventAssemblyAgent
            agent = EventAssemblyAgent(confidence_threshold=0.3)
            result = agent.execute({
                "entities": coded,
                "anchors": st.session_state.get("qa_anchors", []),
                "patient_id": patient_id,
            })
            if result.success:
                st.session_state["ingestion_result"] = result.data
                ir = result.data
                st.success(f"Assembled {len(ir.events)} events, {len(ir.low_confidence_events)} low-confidence")
            else:
                st.error(f"Failed: {result.error}")

    # Show final ingestion results
    if "ingestion_result" in st.session_state:
        ir = st.session_state["ingestion_result"]
        st.divider()
        st.subheader("Final Result: Extracted Events")

        col_a, col_b, col_c = st.columns(3)
        col_a.metric("Events", len(ir.events))
        col_b.metric("Low Confidence", len(ir.low_confidence_events))
        col_c.metric("Sections", len(ir.sections) if ir.sections else "N/A")

        if ir.events:
            event_data = []
            for e in ir.events:
                snomed = e.entities[0].snomed_code if e.entities else None
                event_data.append({
                    "Type": e.event_type.value, "Description": e.description[:50],
                    "SNOMED": snomed or "N/A", "Confidence": f"{e.confidence:.2f}",
                    "Timestamp": str(e.timestamp) if e.timestamp else "N/A",
                })
            st.dataframe(event_data, use_container_width=True)

        if ir.low_confidence_events:
            with st.expander(f"Low Confidence Events ({len(ir.low_confidence_events)})"):
                for e in ir.low_confidence_events:
                    st.write(f"- **{e.description}** (confidence: {e.confidence:.2f}, type: {e.event_type.value})")

        # Build journey
        if st.button("Accept & Build Patient Journey", type="primary", key="btn_build"):
            from knowledge_graph.patient_journey_graph import PatientJourneyGraph
            from knowledge_graph.graph_models import ClinicalEvent

            # Use in-memory NetworkX graph for Quick Analysis (no Neo4j persistence
            # needed — this is an ad-hoc tool, and we don't want events accumulating
            # in Neo4j across runs).
            journey = PatientJourneyGraph(patient_id=ir.patient_id or "quick_analysis")
            for event in ir.events:
                snomed = event.entities[0].snomed_code if event.entities else None
                journey.add_event(ClinicalEvent(
                    event_id=event.event_id, event_type=event.event_type,
                    snomed_code=snomed, description=event.description,
                    timestamp=event.timestamp, metadata=event.metadata,
                ))
            journey.build_temporal_edges()
            st.session_state["loaded_journey"] = journey
            st.success(f"Journey built: {journey.node_count()} events, {journey.edge_count()} edges")

            # Clear intermediate state
            for key in ["qa_sections", "qa_entities", "qa_entities_neg", "qa_anchors", "qa_coded"]:
                st.session_state.pop(key, None)

st.divider()

# ============================================================
# STEP 4: Analyze
# ============================================================
st.header("Step 3: Deviation Analysis")

# Parse JSON if structured input
if input_mode == "JSON Events (Structured)" and raw_input and "loaded_journey" not in st.session_state:
    try:
        data = json.loads(raw_input)
        patient_id = data.get("patient_id", "unknown")
        journey_input = {
            "patient_id": patient_id,
            "events": data.get("events", []),
        }
        st.session_state["json_journey_input"] = journey_input
    except json.JSONDecodeError:
        pass

# Auto-detect pathway from sample selection or loaded patient
detected_pathway = None

# From sample note label
if input_mode == "Clinical Notes (Unstructured)" and "selected_sample" in dir():
    if selected_sample and selected_sample != "(empty — paste your own)":
        label_lower = selected_sample.lower()
        if "[sepsis]" in label_lower:
            detected_pathway = "sepsis"
        elif "[stroke]" in label_lower:
            detected_pathway = "stroke"
        elif "[diabetes]" in label_lower:
            detected_pathway = "diabetes"

# From Neo4j loaded patient
if input_mode == "Load from Neo4j" and "loaded_journey" in st.session_state:
    journey = st.session_state["loaded_journey"]
    pw = getattr(journey, "pathway_id", None)
    if pw and pw in pathway_ids:
        detected_pathway = pw

if detected_pathway and detected_pathway in pathway_ids:
    idx = pathway_ids.index(detected_pathway)
    st.write(f"**Pathway:** `{detected_pathway}` (auto-detected from patient data)")
    pathway_id = detected_pathway
else:
    pathway_id = st.selectbox("Select pathway to compare against", pathway_ids)

patient_conditions = st.text_input("Patient conditions (comma-separated, optional)", placeholder="e.g., Sepsis, CKD")
conditions_list = [c.strip() for c in patient_conditions.split(",") if c.strip()] or None

can_analyze = (
    "loaded_journey" in st.session_state
    or "json_journey_input" in st.session_state
)

if not can_analyze:
    st.info("Complete Step 1 (and Step 2 for clinical notes) to enable analysis.")

if can_analyze and st.button("Run Deviation Analysis", type="primary"):
    with st.spinner("Running deterministic reasoning engine..."):
        pathway = registry.get(pathway_id)
        if pathway is None:
            st.error(f"Pathway '{pathway_id}' not found")
            st.stop()

        if "loaded_journey" in st.session_state:
            journey_input = st.session_state["loaded_journey"]
        else:
            journey_input = st.session_state["json_journey_input"]

        coordinator = PipelineCoordinator(skip_explanation=True)
        result = coordinator.run(PipelineInput(
            pathway=pathway,
            journey=journey_input,
            patient_conditions=conditions_list,
        ))

    if not result.success:
        st.error(f"Analysis failed: {result.error}")
        st.stop()

    st.session_state["last_result"] = result
    st.session_state["last_pathway"] = pathway
    ehr_agent = result.agent_results.get("ehr_ingestion")
    if ehr_agent and ehr_agent.success:
        st.session_state["last_journey"] = ehr_agent.data

    report = result.report

    st.divider()

    # ============================================================
    # STEP 5: Results
    # ============================================================
    st.header("Step 4: Results")

    col_r1, col_r2, col_r3 = st.columns(3)
    col_r1.metric("Compliance Score", f"{report.overall_compliance_score:.0%}")
    col_r2.metric("Deviations", len(report.deviations))
    col_r3.metric("Critical", sum(1 for d in report.deviations if d.severity >= 0.8))

    st.info(report.summary)

    # Deviations
    if report.deviations:
        st.subheader("Detected Deviations")
        for d in sorted(report.deviations, key=lambda x: x.severity, reverse=True):
            severity_icon = "!!!" if d.severity >= 0.8 else "!!" if d.severity >= 0.5 else "!"
            with st.expander(
                f"{severity_icon} **{d.deviation_type.value.replace('_', ' ').title()}** "
                f"— Severity: {d.severity:.2f}"
            ):
                st.write(d.explanation)
                if d.expected_event:
                    st.write(f"**Expected:** {d.expected_event.description}")
                if d.actual_event:
                    st.write(f"**Actual:** {d.actual_event.description}")
                if d.causal_factors:
                    st.write("**Causal factors:**")
                    for f in d.causal_factors:
                        st.write(f"- {f}")
                if d.evidence:
                    st.json(d.evidence)
    else:
        st.success("No deviations detected — patient journey is fully compliant!")

    # Visualizations
    st.subheader("Visualizations")
    tab1, tab2, tab3 = st.tabs(["Timeline", "Pathway Comparison", "HTML Report"])

    journey_for_viz = st.session_state.get("last_journey") or st.session_state.get("loaded_journey")

    with tab1:
        if journey_for_viz:
            try:
                import matplotlib
                matplotlib.use("Agg")
                from visualization.timeline_view import render_timeline

                buf = io.BytesIO()
                render_timeline(journey_for_viz, deviations=report.deviations, output_path=buf)
                buf.seek(0)
                st.image(buf, caption="Patient Event Timeline", use_column_width=True)
            except Exception as e:
                st.warning(f"Timeline rendering error: {e}")
        else:
            st.info("No journey data for timeline.")

    with tab2:
        if pathway and journey_for_viz:
            try:
                import matplotlib
                matplotlib.use("Agg")
                from visualization.pathway_visualizer import render_comparison

                buf2 = io.BytesIO()
                render_comparison(pathway, journey_for_viz, output_path=buf2)
                buf2.seek(0)
                st.image(buf2, caption="Expected Pathway vs Actual Journey", use_column_width=True)
            except Exception as e:
                st.warning(f"Comparison rendering error: {e}")
        else:
            st.info("Need both pathway and journey for comparison.")

    with tab3:
        try:
            from visualization.deviation_report import generate_html_report
            import streamlit.components.v1 as components

            html = generate_html_report(report)
            components.html(html, height=800, scrolling=True)
        except Exception as e:
            st.warning(f"Report rendering error: {e}")
