"""MIMIC-IV Ingestion Wizard — step-by-step with data inspection at each stage.

Stage 1: Set data directory
Stage 2: Scan & filter patients by ICD codes
Stage 3: Preview discharge notes
Stage 4: Run ingestion (6-agent pipeline per note)
Stage 5: Review extracted events before storing
Stage 6: Store in Neo4j
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from dotenv import load_dotenv
load_dotenv()

import streamlit as st

st.set_page_config(page_title="MIMIC Ingestion", layout="wide")
st.title("MIMIC-IV Patient Journey Ingestion")
st.markdown("Step-by-step wizard: inspect data at each stage before it goes to Neo4j.")

# ── STAGE 1: Set Data Directory ──
st.subheader("Stage 1: Data Directory")

data_source = st.radio(
    "Data source",
    [
        "Real Clinical Notes (MT Samples — 45 de-identified notes)",
        "Synthetic Notes (template-generated — 21 notes)",
        "Custom directory",
    ],
    horizontal=True,
)

if data_source.startswith("Real"):
    mimic_dir = "tests/data/mimic_real"
    st.info(
        "**Real clinical notes** from MT Samples (mtsamples.com) — 45 de-identified discharge summaries, "
        "ER reports, and consult notes from actual clinical transcriptions. "
        "15 sepsis-related, 15 stroke-related, 15 diabetes-related."
    )
elif data_source.startswith("Synthetic"):
    mimic_dir = "tests/data/mimic_synthetic"
    st.warning(
        "**Synthetic notes** — generated from templates with randomized values. "
        "Clinically plausible but not from real patients. 7 per pathway (21 total)."
    )
else:
    mimic_dir = st.text_input(
        "Path to MIMIC-IV CSV files",
        value="",
        help="Directory containing discharge.csv, patients.csv, admissions.csv, diagnoses_icd.csv",
    )

st.session_state["mimic_dir"] = mimic_dir

if mimic_dir:
    mimic_path = Path(mimic_dir)
    if not mimic_path.exists():
        st.error(f"Directory not found: {mimic_dir}")
        st.stop()

    from agents.ingestion.mimic.loader import MIMICDataLoader
    loader = MIMICDataLoader(mimic_path)
    available = loader.get_available_files()

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("discharge.csv", "Found" if "discharge" in available else "Missing")
    col2.metric("patients.csv", "Found" if "patients" in available else "Missing")
    col3.metric("admissions.csv", "Found" if "admissions" in available else "Missing")
    col4.metric("diagnoses_icd.csv", "Found" if "diagnoses_icd" in available else "Missing")

    if "discharge" not in available:
        st.error("discharge.csv is required.")
        st.stop()

    st.success(f"Data directory valid: {len(available)} files found")

st.divider()

# ── STAGE 2: Scan & Filter ──
st.subheader("Stage 2: Scan & Filter Patients")
st.markdown("Filters patients by ICD-10/ICD-9 codes for **sepsis**, **stroke**, and **diabetes**.")

col_a, col_b = st.columns(2)
with col_a:
    pathway_filter = st.selectbox("Pathway filter", ["All", "sepsis", "stroke", "diabetes"], key="pw_filter")
with col_b:
    max_notes = st.number_input("Max notes", min_value=1, max_value=500, value=5, step=1)

if st.button("Scan Data", type="primary", key="btn_scan"):
    with st.spinner("Scanning MIMIC data..."):
        from agents.ingestion.mimic.patient_filter import PatientFilter

        loader = MIMICDataLoader(Path(mimic_dir))
        pf = PatientFilter(loader)
        filtered = pf.get_filtered_admissions()

        if pathway_filter != "All":
            filtered = {k: v for k, v in filtered.items() if v == pathway_filter}

        matching_notes = []
        for chunk in loader.stream_discharge_notes(chunk_size=1000):
            for _, row in chunk.iterrows():
                key = (int(row["subject_id"]), int(row["hadm_id"]))
                if key in filtered:
                    matching_notes.append({
                        "note_id": str(row["note_id"]),
                        "subject_id": key[0],
                        "hadm_id": key[1],
                        "pathway": filtered[key],
                        "text_full": str(row.get("text", "")),
                        "charttime": str(row.get("charttime", "")),
                    })

        st.session_state["mimic_matching_notes"] = matching_notes[:max_notes]
        st.session_state["mimic_filtered"] = filtered

        stats = pf.get_stats()
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Total Matching", stats["total"])
        col2.metric("Sepsis", stats.get("sepsis", 0))
        col3.metric("Stroke", stats.get("stroke", 0))
        col4.metric("Diabetes", stats.get("diabetes", 0))

        st.write(f"**Notes selected:** {len(matching_notes[:max_notes])} (of {len(matching_notes)} matching)")

        preview_data = []
        for n in matching_notes[:max_notes]:
            preview_data.append({
                "Note ID": n["note_id"],
                "Patient": n["subject_id"],
                "Admission": n["hadm_id"],
                "Pathway": n["pathway"],
                "Text Length": f"{len(n['text_full']):,} chars",
            })
        st.dataframe(preview_data, use_container_width=True)
        st.success("Scan complete. Proceed to Stage 3 to preview the notes.")

st.divider()

# ── STAGE 3: Preview Notes ──
if "mimic_matching_notes" in st.session_state and st.session_state["mimic_matching_notes"]:
    notes = st.session_state["mimic_matching_notes"]

    st.subheader(f"Stage 3: Preview Discharge Notes ({len(notes)} notes)")
    st.markdown("Inspect the raw clinical text before running the 6-agent pipeline.")

    for i, note in enumerate(notes[:15]):
        with st.expander(
            f"Note {note['note_id']} | Patient {note['subject_id']} | {note['pathway']} | {len(note['text_full']):,} chars",
            expanded=(i == 0),
        ):
            col1, col2, col3 = st.columns(3)
            col1.write(f"**Patient:** {note['subject_id']}")
            col2.write(f"**Admission:** {note['hadm_id']}")
            col3.write(f"**Pathway:** {note['pathway']}")
            st.text(note["text_full"][:5000])
            if len(note["text_full"]) > 5000:
                st.caption(f"... +{len(note['text_full']) - 5000} more chars")

    if len(notes) > 15:
        st.caption(f"+{len(notes) - 15} more notes not shown in preview")

    st.success("Review the clinical notes above. Proceed to Stage 4 to run the ingestion pipeline.")

st.divider()

# ── STAGE 4: Run Ingestion Pipeline ──
if "mimic_matching_notes" in st.session_state and st.session_state["mimic_matching_notes"]:
    notes = st.session_state["mimic_matching_notes"]

    st.subheader("Stage 4: Run 6-Agent Ingestion Pipeline")
    st.markdown("""
    Each note goes through:
    **Section Parsing** → **Clinical NER** → **Negation Detection** → **Temporal Extraction** → **Code Mapping** → **Event Assembly**
    """)

    col_a, col_b = st.columns(2)
    with col_a:
        rate_limit = st.number_input("LLM rate limit (req/min)", min_value=1, value=30, step=5, key="rl")
    with col_b:
        confidence = st.slider("Confidence threshold", 0.0, 1.0, 0.5, 0.05, key="conf")

    est_time = len(notes) * 30
    st.caption(f"Estimated time: ~{est_time // 60}m {est_time % 60}s ({len(notes)} notes x ~30s/note)")

    if st.button("Run Ingestion Pipeline", type="primary", key="btn_ingest"):
        from agents.ingestion.mimic.loader import MIMICDataLoader
        from agents.ingestion.mimic.patient_filter import PatientFilter
        from agents.ingestion.mimic.enricher import NoteEnricher
        from agents.ingestion.mimic.rate_limiter import SyncRateLimiter
        from agents.ingestion.section_parser_agent import SectionParserAgent
        from agents.ingestion.clinical_ner_agent import ClinicalNERAgent
        from agents.ingestion.negation_detection_agent import NegationDetectionAgent
        from agents.ingestion.temporal_extraction_agent import TemporalExtractionAgent
        from agents.ingestion.code_mapping_agent import CodeMappingAgent
        from agents.ingestion.event_assembly_agent import EventAssemblyAgent
        from agents.ingestion.mimic.note_processor import NoteProcessor
        from agents.llm_client import LLMClient

        llm = LLMClient()
        loader = MIMICDataLoader(Path(mimic_dir))
        pf = PatientFilter(loader)
        enricher = NoteEnricher(loader, pf)
        limiter = SyncRateLimiter(rate_per_minute=rate_limit)

        # Create individual agents for visibility
        section_parser = SectionParserAgent(llm_client=llm)
        ner_agent = ClinicalNERAgent(llm_client=llm)
        negation_agent = NegationDetectionAgent(llm_client=llm)
        temporal_agent = TemporalExtractionAgent(llm_client=llm)
        code_mapper = CodeMappingAgent(llm_client=llm)
        assembler = EventAssemblyAgent(confidence_threshold=confidence)

        # Also create processor for final event building
        processor = NoteProcessor(llm_client=llm, confidence_threshold=confidence, rate_limiter=limiter)

        processed_results = []
        progress = st.progress(0, text="Starting pipeline...")

        for i, note in enumerate(notes):
            progress.progress(i / len(notes), text=f"Note {i+1}/{len(notes)}: Patient {note['subject_id']}")

            enriched = enricher.enrich_note(
                {"note_id": note["note_id"], "subject_id": note["subject_id"],
                 "hadm_id": note["hadm_id"], "text": note["text_full"],
                 "charttime": note["charttime"]},
                note["pathway"],
            )

            note_container = st.expander(
                f"Note {i+1}/{len(notes)} — Patient {note['subject_id']} ({note['pathway']})",
                expanded=True,
            )

            with note_container:
                text = enriched.text
                agent_results = {}

                # Run all 6 agents and store results
                agent_data = {}

                # Agent 1: Section Parser
                st.write("**Agent 1: Section Parser** (regex + LLM)")
                if limiter: limiter.acquire()
                a1 = section_parser.execute(text)
                sections = a1.data if a1.success else []
                section_names = [s.section_type.value for s in sections]
                st.write(f"  {len(sections)} sections: {', '.join(section_names)}")
                agent_data["sections"] = [{"Type": s.section_type.value, "Chars": len(s.text), "Preview": s.text[:150]} for s in sections]

                # Agent 2: Clinical NER
                st.write("**Agent 2: Clinical NER** (LLM)")
                if limiter: limiter.acquire()
                a2 = ner_agent.execute(sections)
                entities = a2.data if a2.success else []
                ner_types = {}
                for e in entities:
                    ner_types[e.entity_type.value] = ner_types.get(e.entity_type.value, 0) + 1
                st.write(f"  {len(entities)} entities: {ner_types}")
                agent_data["entities"] = [{"Text": e.text[:50], "Type": e.entity_type.value, "Section": e.section.value, "Confidence": f"{e.confidence:.2f}"} for e in entities]

                # Agent 3: Negation Detection
                st.write("**Agent 3: Negation Detection** (NegEx rules)")
                a3 = negation_agent.execute({"entities": entities, "text": text})
                entities_neg = a3.data if a3.success else entities
                neg_count = sum(1 for e in entities_neg if e.negated)
                st.write(f"  {neg_count} negated, {len(entities_neg) - neg_count} affirmed")
                agent_data["negated"] = [{"Text": e.text[:50], "Type": e.entity_type.value} for e in entities_neg if e.negated]

                # Agent 4: Temporal Extraction
                st.write("**Agent 4: Temporal Extraction** (LLM)")
                if limiter: limiter.acquire()
                a4 = temporal_agent.execute({"entities": entities_neg, "text": text})
                anchors = a4.data if a4.success else []
                st.write(f"  {len(anchors)} temporal anchors found")
                agent_data["anchors"] = [{"Entity": a.entity_ref[:40], "Absolute": str(a.absolute_time)[:19] if a.absolute_time else "N/A", "Relative": a.relative_expression or "N/A", "Confidence": f"{a.confidence:.2f}"} for a in anchors]

                # Agent 5: Code Mapping
                st.write("**Agent 5: Code Mapping** (SNOMED lookup + LLM)")
                affirmed = [e for e in entities_neg if not e.negated]
                if limiter: limiter.acquire()
                a5 = code_mapper.execute(affirmed)
                coded = a5.data if a5.success else []
                mapped = sum(1 for c in coded if c.snomed_code)
                st.write(f"  {mapped}/{len(coded)} entities mapped to SNOMED codes")
                agent_data["coded"] = []
                for c in coded:
                    method = "exact" if c.code_confidence >= 1.0 else "fuzzy" if c.code_confidence >= 0.85 else "LLM" if c.code_confidence >= 0.5 else "unmapped"
                    agent_data["coded"].append({"Entity": c.text[:40], "Type": c.entity_type.value, "SNOMED": c.snomed_code or "—", "Method": method, "Conf": f"{c.code_confidence:.2f}"})

                # Agent 6: Event Assembly
                st.write("**Agent 6: Event Assembly** (deterministic)")
                a6 = assembler.execute({
                    "entities": coded,
                    "anchors": anchors,
                    "patient_id": f"mimic_{note['subject_id']}_{note['hadm_id']}",
                })

                if a6.success:
                    ir = a6.data
                    events_assembled = ir.events
                    low_conf = ir.low_confidence_events
                    st.write(f"  {len(events_assembled)} events, {len(low_conf)} low-confidence")
                    agent_data["events"] = []
                    for ev in events_assembled:
                        snomed = ev.entities[0].snomed_code if ev.entities else None
                        agent_data["events"].append({"Type": ev.event_type.value, "Description": ev.description[:50], "SNOMED": snomed or "—", "Timestamp": str(ev.timestamp)[:19] if ev.timestamp else "N/A", "Confidence": f"{ev.confidence:.2f}"})

                    # Build full result (including ICD events)
                    result = processor.process_note(enriched)
                    processed_results.append({
                        "note_id": note["note_id"],
                        "subject_id": note["subject_id"],
                        "hadm_id": note["hadm_id"],
                        "pathway": note["pathway"],
                        "success": result.success,
                        "error": result.error,
                        "events": result.events,
                        "low_confidence": result.low_confidence_count,
                        "agent_data": agent_data,
                    })
                    st.success(f"Done — {len(result.events)} total events")
                else:
                    processed_results.append({
                        "note_id": note["note_id"],
                        "subject_id": note["subject_id"],
                        "hadm_id": note["hadm_id"],
                        "pathway": note["pathway"],
                        "success": False,
                        "error": a6.error,
                        "events": [],
                        "low_confidence": 0,
                        "agent_data": agent_data,
                    })
                    st.error(f"Assembly failed: {a6.error}")

        progress.progress(1.0, text="Pipeline complete!")
        st.session_state["mimic_processed"] = processed_results

        ok = sum(1 for r in processed_results if r["success"])
        failed = sum(1 for r in processed_results if not r["success"])
        total_events = sum(len(r["events"]) for r in processed_results if r["success"])

        st.divider()
        col1, col2, col3 = st.columns(3)
        col1.metric("Processed", ok)
        col2.metric("Failed", failed)
        col3.metric("Total Events Extracted", total_events)

        st.success("Ingestion complete. Review extracted events in Stage 5.")

st.divider()

# ── STAGE 5: Review Extracted Events ──
if "mimic_processed" in st.session_state:
    results = st.session_state["mimic_processed"]

    st.subheader("Stage 5: Review Extracted Events")
    st.markdown("Inspect what the 6-agent pipeline extracted from each note.")

    # Summary table
    summary_data = []
    for r in results:
        summary_data.append({
            "Status": "OK" if r["success"] else "FAILED",
            "Patient": r["subject_id"],
            "Pathway": r["pathway"],
            "Events": len(r["events"]) if r["success"] else 0,
            "Low Conf. Skipped": r["low_confidence"],
            "Error": r.get("error", "")[:50] if r.get("error") else "",
        })
    st.dataframe(summary_data, use_container_width=True)

    # Detail per patient with agent-by-agent data
    for idx, r in enumerate(results):
        if not r["success"]:
            continue

        with st.expander(
            f"Patient {r['subject_id']} | {r['pathway']} | {len(r['events'])} events",
        ):
            ad = r.get("agent_data", {})

            # Agent-by-agent tabs
            t1, t2, t3, t4, t5, t6 = st.tabs([
                f"1. Sections ({len(ad.get('sections', []))})",
                f"2. Entities ({len(ad.get('entities', []))})",
                f"3. Negated ({len(ad.get('negated', []))})",
                f"4. Temporal ({len(ad.get('anchors', []))})",
                f"5. Coded ({len(ad.get('coded', []))})",
                f"6. Events ({len(ad.get('events', []))})",
            ])

            with t1:
                if ad.get("sections"):
                    st.dataframe(ad["sections"], use_container_width=True)
                else:
                    st.info("No section data")

            with t2:
                if ad.get("entities"):
                    st.dataframe(ad["entities"], use_container_width=True)
                else:
                    st.info("No entity data")

            with t3:
                if ad.get("negated"):
                    st.dataframe(ad["negated"], use_container_width=True)
                else:
                    st.info("No negated entities")

            with t4:
                if ad.get("anchors"):
                    st.dataframe(ad["anchors"], use_container_width=True)
                else:
                    st.info("No temporal anchors")

            with t5:
                if ad.get("coded"):
                    st.dataframe(ad["coded"], use_container_width=True)
                else:
                    st.info("No code mappings")

            with t6:
                if ad.get("events"):
                    st.dataframe(ad["events"], use_container_width=True)
                else:
                    st.info("No assembled events")

            # Also show final events (with ICD codes added)
            st.write(f"**Final events (including ICD diagnoses): {len(r['events'])}**")
            event_data = []
            for e in r["events"]:
                event_data.append({
                    "Type": e.event_type.value,
                    "Description": e.description[:60],
                    "SNOMED": e.snomed_code or "N/A",
                    "ICD-10": e.icd10_code or "N/A",
                    "Timestamp": str(e.timestamp)[:19] if e.timestamp else "N/A",
                    "Source": e.metadata.get("source", "pipeline"),
                })
            st.dataframe(event_data, use_container_width=True)

    st.success("Review complete. Proceed to Stage 6 to store in Neo4j.")

st.divider()

# ── STAGE 6: Store in Neo4j ──
if "mimic_processed" in st.session_state:
    results = st.session_state["mimic_processed"]
    successful = [r for r in results if r["success"] and r["events"]]

    st.subheader("Stage 6: Store in Neo4j")

    total_events = sum(len(r["events"]) for r in successful)

    st.write(f"**{len(successful)} patient journeys** with **{total_events} events** ready to store.")

    store_preview = []
    for r in successful:
        patient_id = f"mimic_{r['subject_id']}_{r['hadm_id']}"
        store_preview.append({
            "Neo4j Patient ID": patient_id,
            "Pathway": r["pathway"],
            "Events": len(r["events"]),
        })
    if store_preview:
        st.dataframe(store_preview, use_container_width=True)

    col_store, col_discard = st.columns(2)

    with col_store:
        if st.button("Store All in Neo4j", type="primary", key="btn_store"):
            from knowledge_graph.graph_factory import create_patient_journey_graph

            stored_count = 0
            stored_events = 0
            store_progress = st.progress(0, text="Storing...")

            for i, r in enumerate(successful):
                patient_id = f"mimic_{r['subject_id']}_{r['hadm_id']}"
                journey = create_patient_journey_graph(patient_id=patient_id, pathway_id=r["pathway"])

                for event in r["events"]:
                    journey.add_event(event)
                if hasattr(journey, "build_temporal_edges"):
                    journey.build_temporal_edges()

                stored_count += 1
                stored_events += len(r["events"])
                store_progress.progress(
                    (i + 1) / len(successful),
                    text=f"Stored {stored_count}/{len(successful)}: {patient_id}",
                )

            st.success(f"Stored {stored_count} journeys, {stored_events} events in Neo4j!")

            # Neo4j totals
            try:
                from knowledge_graph.neo4j_connection import Neo4jConnection, NEO4J_AVAILABLE
                if NEO4J_AVAILABLE:
                    c = Neo4jConnection()
                    if c.health_check()["status"] == "healthy":
                        with c.get_session() as session:
                            r1 = session.run("MATCH (m:PatientJourneyMeta) RETURN count(m) AS cnt")
                            r2 = session.run("MATCH (n:ClinicalEvent) RETURN count(n) AS cnt")
                            st.write(f"**Neo4j totals:** {r1.single()['cnt']} journeys, {r2.single()['cnt']} events")
            except Exception:
                pass

            for key in ["mimic_matching_notes", "mimic_processed", "mimic_filtered"]:
                st.session_state.pop(key, None)
            st.balloons()

    with col_discard:
        if st.button("Discard", key="btn_discard_mimic"):
            for key in ["mimic_matching_notes", "mimic_processed", "mimic_filtered"]:
                st.session_state.pop(key, None)
            st.info("Discarded.")
            st.rerun()
