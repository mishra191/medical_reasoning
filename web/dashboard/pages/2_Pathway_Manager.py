"""Pathway Manager — browse built-in pathways, ingest guidelines from internet."""

import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from dotenv import load_dotenv
load_dotenv()

import streamlit as st

st.set_page_config(page_title="Pathway Manager", layout="wide")
st.title("Pathway Manager")

st.markdown("""
A **pathway** defines the expected clinical guideline — what SHOULD happen for a patient.
This page shows built-in pathways and lets you create new ones from internet guidelines.
""")

from pathways.pathway_registry import PathwayRegistry

registry = PathwayRegistry.get_instance()
pathway_ids = registry.list_pathways()

# ══════════════════════════════════════════════
# SECTION 1: Built-in Pathways
# ══════════════════════════════════════════════
st.header("Built-in Pathways (from project code)")

st.info(
    "These 3 pathways are **hardcoded in the project source code** "
    f"(`pathways/sepsis_pathway.py`, `stroke_pathway.py`, `diabetes_pathway.py`). "
    "They were manually written based on real clinical guidelines and are always available — "
    "no Neo4j or internet needed. They serve as the baseline for deviation detection."
)

builtin_ids = ["sepsis", "stroke", "diabetes"]
available_builtins = [pid for pid in builtin_ids if pid in pathway_ids]

for pid in available_builtins:
    pw = registry.get(pid)
    if not pw:
        continue
    name = getattr(pw, "pathway_name", pid)

    with st.expander(f"{name} — {pw.node_count()} steps, {pw.edge_count()} edges"):
        st.caption(f"Source: `pathways/{pid}_pathway.py` (hardcoded)")

        col1, col2, col3 = st.columns(3)
        col1.metric("Steps", pw.node_count())
        col2.metric("Edges", pw.edge_count())
        col3.metric("Temporal Constraints", len(pw.get_temporal_constraints()))

        # Steps table
        sorted_events = pw.topological_sort()
        step_data = []
        for i, e in enumerate(sorted_events):
            step_data.append({
                "Order": i + 1,
                "ID": e.event_id,
                "Type": e.event_type.value,
                "Description": e.description,
                "SNOMED": e.snomed_code or "N/A",
            })
        st.dataframe(step_data, use_container_width=True)

        # Temporal constraints
        constraints = pw.get_temporal_constraints()
        if constraints:
            tc_data = []
            for c in constraints:
                tc_data.append({
                    "From": c.source_event_id, "To": c.target_event_id,
                    "Relation": c.relation.value,
                    "Max Minutes": c.max_duration_minutes or "N/A",
                })
            st.dataframe(tc_data, use_container_width=True)

        # Graph viz
        try:
            import matplotlib
            matplotlib.use("Agg")
            from visualization.pathway_visualizer import render_pathway
            buf = io.BytesIO()
            render_pathway(pw, output_path=buf)
            buf.seek(0)
            st.image(buf, caption=f"{name} Graph", use_column_width=True)
        except Exception:
            pass

st.divider()

# ══════════════════════════════════════════════
# SECTION 2: Neo4j Stored Pathways (from guideline ingestion)
# ══════════════════════════════════════════════
st.header("Guideline-Ingested Pathways (from internet → Neo4j)")

already_ingested = set()
neo4j_pathways = []
try:
    from knowledge_graph.neo4j_connection import Neo4jConnection, NEO4J_AVAILABLE
    if NEO4J_AVAILABLE:
        conn = Neo4jConnection()
        if conn.health_check()["status"] == "healthy":
            with conn.get_session() as session:
                result = session.run("""
                    MATCH (m:PathwayMeta)
                    WHERE m.pathway_id STARTS WITH 'guideline_'
                    OPTIONAL MATCH (e:ClinicalEvent {graph_id: m.graph_id})
                    RETURN m.pathway_id AS pathway_id, m.pathway_name AS name, count(e) AS event_count
                """)
                neo4j_pathways = [dict(rec) for rec in result]
                already_ingested = {p["pathway_id"] for p in neo4j_pathways}
except Exception:
    pass

if neo4j_pathways:
    st.info(f"These pathways were **created by the LLM** from real clinical guideline websites and stored in Neo4j.")
    pw_data = []
    for p in neo4j_pathways:
        pw_data.append({
            "Pathway ID": p["pathway_id"],
            "Name": p["name"] or "N/A",
            "Events": p["event_count"],
            "Source": "Internet → LLM → Neo4j",
        })
    st.dataframe(pw_data, use_container_width=True)
else:
    st.info("No guideline-ingested pathways yet. Use the wizard below to create one.")

st.divider()

# ══════════════════════════════════════════════
# SECTION 3: Guideline Ingestion Wizard
# ══════════════════════════════════════════════
st.header("Ingest New Pathway from Internet")
st.markdown("""
**Step-by-step wizard** — see exactly what data flows at each stage:

`Select source` → `Crawl website + PDFs` → `LLM cleans content` → `LLM creates pathway` → `Validate` → `Store in Neo4j`
""")

from agents.guideline.source_registry import GuidelineSourceRegistry
source_registry = GuidelineSourceRegistry()
all_sources = source_registry.get_sources()

# ── STAGE 1: Select Source ──
st.subheader("Stage 1: Select Source")
source_options = {}
for s in all_sources:
    tag = " [already in Neo4j]" if f"guideline_{s.source_id}" in already_ingested else ""
    source_options[f"{s.name} [{s.clinical_domain}]{tag}"] = s

selected_label = st.selectbox("Pick a clinical guideline source", list(source_options.keys()))
selected_source = source_options[selected_label]
st.caption(f"URL: `{selected_source.url}`")
st.caption(f"Type: {selected_source.source_type} | Domain: {selected_source.clinical_domain}")

# ── STAGE 2: Fetch & Crawl ──
st.subheader("Stage 2: Fetch from Internet (crawl sub-pages + download PDFs)")

st.markdown("""
The collector will:
1. Fetch the **landing page** at the URL above
2. Find all **sub-page links** (guideline sections, recommendations, chapters)
3. Download and extract text from **PDFs** linked on the page
4. Combine everything into one document
""")

if st.button("Fetch & Crawl", type="primary", key="btn_fetch"):
    with st.spinner(f"Crawling {selected_source.url}..."):
        from agents.guideline.collection_agent import GuidelineCollectionAgent
        collector = GuidelineCollectionAgent(
            staging_dir="airflow/data/staging",
            max_pages=10, crawl_subpages=True, download_pdfs=True,
        )
        fetch_result = collector.execute([selected_source])

        if fetch_result.failed or not fetch_result.data:
            st.error(f"Fetch failed: {fetch_result.error}")
        else:
            doc = fetch_result.data[0]
            st.session_state["gl_fetched_doc"] = doc

            sections = doc.raw_content.split("===")
            main_pages = [s for s in sections if "Main Page:" in s]
            sub_pages = [s for s in sections if "Sub-page:" in s]
            pdf_pages = [s for s in sections if "PDF:" in s]

            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Total Content", f"{len(doc.raw_content):,} chars")
            col2.metric("Main Page", len(main_pages))
            col3.metric("Sub-pages Crawled", len(sub_pages))
            col4.metric("PDFs Extracted", len(pdf_pages))

            # Show what was collected
            st.write("**Pages collected:**")
            for section in sections:
                header = section.strip().split("\n")[0][:120] if section.strip() else ""
                if header and ("Main Page:" in header or "Sub-page:" in header or "PDF:" in header):
                    st.write(f"- {header}")

            # Show raw content preview
            with st.expander("Raw Content Preview (first 5000 chars)"):
                st.text(doc.raw_content[:5000])
                if len(doc.raw_content) > 5000:
                    st.caption(f"... +{len(doc.raw_content) - 5000:,} more chars")

            # Show PDF content if any
            if pdf_pages:
                with st.expander(f"PDF Content ({len(pdf_pages)} PDFs)"):
                    for pdf_section in pdf_pages:
                        lines = pdf_section.strip().split("\n")
                        if lines:
                            st.write(f"**{lines[0][:100]}**")
                            st.text("\n".join(lines[1:500]))
                            if len(lines) > 500:
                                st.caption(f"... +{len(lines) - 500} more lines")

            st.success("Fetch complete. This is the raw data from the internet. Proceed to Stage 3 to clean it.")

# ── STAGE 3: Clean ──
if "gl_fetched_doc" in st.session_state:
    st.subheader("Stage 3: LLM Cleans & Extracts Clinical Content")

    st.markdown("""
    The LLM reads the raw HTML/text and:
    - **Removes** navigation, headers, footers, ads, sidebars
    - **Keeps** clinical protocol text, medication recommendations, timing constraints
    - **Identifies** the evidence level (A, B, C) if mentioned
    """)

    if st.button("Run Cleaning (LLM)", type="primary", key="btn_clean"):
        with st.spinner("LLM extracting clinical content..."):
            from agents.guideline.cleaning_agent import GuidelineCleaningAgent
            from agents.llm_client import LLMClient

            cleaner = GuidelineCleaningAgent(llm_client=LLMClient())
            clean_result = cleaner.execute([st.session_state["gl_fetched_doc"]])

            if clean_result.failed:
                st.error(f"Cleaning failed: {clean_result.error}")
            else:
                cleaned = clean_result.data[0]
                st.session_state["gl_cleaned"] = cleaned

                raw_len = len(st.session_state["gl_fetched_doc"].raw_content)
                clean_len = len(cleaned.clinical_content)
                reduction = ((raw_len - clean_len) / raw_len * 100) if raw_len > 0 else 0

                col1, col2, col3, col4 = st.columns(4)
                col1.metric("Title", cleaned.title[:40])
                col2.metric("Before", f"{raw_len:,} chars")
                col3.metric("After", f"{clean_len:,} chars")
                col4.metric("Reduction", f"{reduction:.0f}%")

                if cleaned.evidence_level:
                    st.write(f"**Evidence Level:** {cleaned.evidence_level}")

                if cleaned.sections:
                    st.write("**Sections identified:**")
                    for s in cleaned.sections:
                        st.write(f"- {s}")

                # Show the cleaned content side-by-side with raw
                st.write("**Cleaned Clinical Content:**")
                st.text(cleaned.clinical_content[:8000])
                if len(cleaned.clinical_content) > 8000:
                    st.caption(f"... +{len(cleaned.clinical_content) - 8000:,} more chars")

                st.success("Cleaning done. This is what the LLM extracted. Proceed to Stage 4 to create the pathway.")

# ── STAGE 4: Create Pathway ──
if "gl_cleaned" in st.session_state:
    st.subheader("Stage 4: LLM Creates Pathway (3-step chain)")

    st.markdown("""
    The LLM runs 3 separate calls:
    1. **Extract clinical steps** — discrete procedures, assessments, medications
    2. **Extract temporal constraints** — "within 60 minutes", "before discharge"
    3. **Extract conditional branches** — "if lactate > 4, then IV fluids"

    Then SNOMED codes are mapped via deterministic lookup + LLM fallback.
    """)

    if st.button("Create Pathway (LLM)", type="primary", key="btn_create"):
        with st.spinner("LLM creating pathway (3 calls)..."):
            from agents.guideline.pathway_creation_agent import PathwayCreationAgent
            from agents.llm_client import LLMClient

            creator = PathwayCreationAgent(llm_client=LLMClient())
            create_result = creator.execute(st.session_state["gl_cleaned"])

            if create_result.failed:
                st.error(f"Creation failed: {create_result.error}")
            else:
                pw = create_result.data
                st.session_state["gl_pathway"] = pw

                col1, col2, col3 = st.columns(3)
                col1.metric("Steps Extracted", pw.node_count())
                col2.metric("Edges (connections)", pw.edge_count())
                col3.metric("Temporal Constraints", len(pw.get_temporal_constraints()))

                # Steps table
                st.write("**Pathway Steps** (what the LLM extracted as the clinical procedure):")
                events = pw.topological_sort()
                event_data = []
                for i, e in enumerate(events):
                    event_data.append({
                        "Order": i + 1,
                        "ID": e.event_id,
                        "Type": e.event_type.value,
                        "Description": e.description[:100],
                        "SNOMED Code": e.snomed_code or "Not mapped",
                    })
                st.dataframe(event_data, use_container_width=True)

                # Temporal constraints
                constraints = pw.get_temporal_constraints()
                if constraints:
                    st.write("**Temporal Constraints** (timing rules between steps):")
                    tc_data = []
                    for c in constraints:
                        tc_data.append({
                            "From Step": c.source_event_id,
                            "To Step": c.target_event_id,
                            "Relation": c.relation.value,
                            "Max Time": f"{c.max_duration_minutes} min" if c.max_duration_minutes else "N/A",
                        })
                    st.dataframe(tc_data, use_container_width=True)

                # Conditional branches
                edges = pw.get_edges()
                cond_edges = [e for e in edges if e.condition is not None]
                if cond_edges:
                    st.write("**Conditional Branches** (decision points):")
                    for e in cond_edges:
                        c = e.condition
                        st.write(f"- If `{c.condition_field}` {c.condition_operator} `{c.condition_value}` → go to `{e.target_event_id}`")
                        if c.description:
                            st.caption(f"  {c.description}")

                # Graph visualization
                try:
                    import matplotlib
                    matplotlib.use("Agg")
                    from visualization.pathway_visualizer import render_pathway
                    buf = io.BytesIO()
                    render_pathway(pw, output_path=buf)
                    buf.seek(0)
                    st.image(buf, caption="Generated Pathway Graph", use_column_width=True)
                except Exception:
                    pass

                st.success("Pathway created from the guideline. Proceed to Stage 5 to validate quality.")

# ── STAGE 5: Validate ──
if "gl_pathway" in st.session_state:
    st.subheader("Stage 5: Validate Quality (deterministic checks)")

    st.markdown("""
    5 automated checks — **no LLM**, purely deterministic:
    1. **Structural** — is the graph connected? has a root? no cycles?
    2. **SNOMED codes** — what % of steps have valid codes?
    3. **Temporal consistency** — are time constraints contradictory?
    4. **Completeness** — has assessment + treatment + diagnostic steps?
    5. **Plausibility** — are time ranges reasonable (not 0 min or 30 days)?
    """)

    if st.button("Run Validation", type="primary", key="btn_validate"):
        from agents.guideline.validation_agent import PathwayValidationAgent
        from agents.guideline.confidence_scorer import compute_pathway_confidence, evidence_level_to_score

        validator = PathwayValidationAgent()
        val_result = validator.execute({"pathway": st.session_state["gl_pathway"]})

        if val_result.failed:
            st.error(f"Validation failed: {val_result.error}")
        else:
            report = val_result.data
            cleaned = st.session_state.get("gl_cleaned")
            evidence = cleaned.evidence_level if cleaned else None
            source_quality = evidence_level_to_score(evidence)
            confidence = compute_pathway_confidence(report, source_quality)

            st.session_state["gl_validation"] = report
            st.session_state["gl_confidence"] = confidence

            # Score breakdown
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Overall Confidence", f"{confidence:.2f}")
            col2.metric("Valid", "Yes" if report.is_valid else "No")
            col3.metric("Issues Found", len(report.issues))
            col4.metric("Source Quality", f"{source_quality:.1f}")

            st.write("**Score Breakdown:**")
            breakdown_data = [{
                "Structural (30%)": f"{report.structural_score:.2f}",
                "SNOMED Coverage (25%)": f"{report.code_coverage_score:.2f}",
                "Temporal (25%)": f"{report.temporal_completeness_score:.2f}",
                "Completeness (20%)": f"{report.completeness_score:.2f}",
            }]
            st.dataframe(breakdown_data, use_container_width=True)

            if report.issues:
                st.write("**Issues:**")
                for issue in report.issues:
                    icon = {"error": "X", "warning": "!", "info": "i"}.get(issue.severity, "?")
                    color = {"error": "red", "warning": "orange", "info": "blue"}.get(issue.severity, "gray")
                    st.write(f"- [{icon}] **{issue.category}**: {issue.description}")
            else:
                st.write("No issues found!")

            st.success("Validation complete. Review the scores above, then store in Neo4j.")

# ── STAGE 6: Store in Neo4j ──
if "gl_validation" in st.session_state and "gl_pathway" in st.session_state:
    st.subheader("Stage 6: Store in Neo4j")

    pw = st.session_state["gl_pathway"]
    confidence = st.session_state.get("gl_confidence", 0)
    cleaned = st.session_state.get("gl_cleaned")

    store_id = f"guideline_{selected_source.source_id}"
    pname = getattr(pw, "pathway_name", cleaned.title if cleaned else selected_source.name)

    st.markdown("**What will be stored in Neo4j:**")
    summary_data = [{
        "Pathway ID": store_id,
        "Name": pname,
        "Steps": pw.node_count(),
        "Edges": pw.edge_count(),
        "Constraints": len(pw.get_temporal_constraints()),
        "Confidence": f"{confidence:.2f}",
        "Source": selected_source.url[:60],
    }]
    st.dataframe(summary_data, use_container_width=True)

    if store_id in already_ingested:
        st.warning(f"`{store_id}` already exists in Neo4j — storing will **replace** the old version.")

    col_store, col_discard = st.columns(2)

    with col_store:
        if st.button("Store in Neo4j", type="primary", key="btn_store"):
            try:
                from knowledge_graph.neo4j_connection import Neo4jConnection, NEO4J_AVAILABLE
                if NEO4J_AVAILABLE and Neo4jConnection().health_check()["status"] == "healthy":
                    from knowledge_graph.neo4j_pathway_graph import Neo4jPathwayGraph
                    neo4j_pw = Neo4jPathwayGraph(pathway_id=store_id, pathway_name=pname)
                    neo4j_pw.clear()
                    neo4j_pw.save_from_memory(pw)
                    st.success(f"Stored `{store_id}` in Neo4j!")
                    st.session_state["gl_just_stored"] = store_id
                    st.balloons()
                else:
                    st.error("Neo4j not available")
            except Exception as e:
                st.error(f"Storage failed: {e}")

    with col_discard:
        if st.button("Discard", key="btn_discard"):
            for key in ["gl_fetched_doc", "gl_cleaned", "gl_pathway", "gl_validation", "gl_confidence", "gl_just_stored"]:
                st.session_state.pop(key, None)
            st.info("Discarded.")
            st.rerun()

# ── POST-STORE: Verify what's in Neo4j ──
if "gl_just_stored" in st.session_state:
    stored_id = st.session_state["gl_just_stored"]

    st.subheader("Stored in Neo4j — Verification")
    st.markdown(f"Reading back `{stored_id}` from Neo4j to confirm what was saved:")

    try:
        from knowledge_graph.neo4j_connection import Neo4jConnection
        from knowledge_graph.neo4j_pathway_graph import Neo4jPathwayGraph

        neo4j_pw = Neo4jPathwayGraph(pathway_id=stored_id, pathway_name="")
        neo4j_events = neo4j_pw.get_events()
        neo4j_edges = neo4j_pw.get_edges()
        neo4j_constraints = neo4j_pw.get_temporal_constraints()

        col1, col2, col3 = st.columns(3)
        col1.metric("Events in Neo4j", len(neo4j_events))
        col2.metric("Edges in Neo4j", len(neo4j_edges))
        col3.metric("Temporal Constraints", len(neo4j_constraints))

        # Show events read back from Neo4j
        st.write("**Events stored in Neo4j** (read directly from database):")
        neo4j_event_data = []
        for e in neo4j_events:
            neo4j_event_data.append({
                "Event ID": e.event_id,
                "Type": e.event_type.value,
                "Description": e.description[:80],
                "SNOMED": e.snomed_code or "N/A",
                "Timestamp": str(e.timestamp)[:19] if e.timestamp else "N/A",
            })
        st.dataframe(neo4j_event_data, use_container_width=True)

        # Show edges
        if neo4j_edges:
            st.write("**Edges stored in Neo4j:**")
            edge_data = []
            for edge in neo4j_edges:
                tc = edge.temporal_constraint
                edge_data.append({
                    "From": edge.source_event_id,
                    "To": edge.target_event_id,
                    "Mandatory": edge.is_mandatory,
                    "Relation": tc.relation.value if tc else "N/A",
                    "Max Minutes": tc.max_duration_minutes if tc else "N/A",
                    "Has Condition": "Yes" if edge.condition else "No",
                })
            st.dataframe(edge_data, use_container_width=True)

        # Show graph visualization of what's in Neo4j
        st.write("**Pathway graph (from Neo4j):**")
        try:
            import matplotlib
            matplotlib.use("Agg")
            from visualization.pathway_visualizer import render_pathway

            in_memory = neo4j_pw.load_to_memory()
            buf = io.BytesIO()
            render_pathway(in_memory, output_path=buf)
            buf.seek(0)
            st.image(buf, caption=f"Pathway '{stored_id}' as stored in Neo4j", use_column_width=True)
        except Exception:
            pass

        # Neo4j raw Cypher stats
        conn = Neo4jConnection()
        with conn.get_session() as session:
            r1 = session.run("MATCH (m:PathwayMeta) RETURN count(m) AS cnt")
            r2 = session.run("MATCH (n:ClinicalEvent) RETURN count(n) AS cnt")
            r3 = session.run("MATCH ()-[r]->() RETURN count(r) AS cnt")
            st.write("**Neo4j database totals:**")
            st.write(f"- Pathways: {r1.single()['cnt']}")
            st.write(f"- Clinical events: {r2.single()['cnt']}")
            st.write(f"- Relationships: {r3.single()['cnt']}")

        st.caption(f"You can also view this in Neo4j Browser at http://localhost:7474 — "
                   f"try: `MATCH (n:ClinicalEvent {{graph_id: '{stored_id}'}}) RETURN n`")

    except Exception as e:
        st.error(f"Error reading from Neo4j: {e}")

    if st.button("Done — Start New Ingestion", key="btn_done"):
        for key in ["gl_fetched_doc", "gl_cleaned", "gl_pathway", "gl_validation", "gl_confidence", "gl_just_stored"]:
            st.session_state.pop(key, None)
        st.rerun()

st.divider()

# ══════════════════════════════════════════════
# SECTION 4: Pending Guideline Reviews
# ══════════════════════════════════════════════
st.header("Pending Guideline Reviews")

try:
    from web.api.routes_guideline_review import _pending_store

    pending = _pending_store.list_pending()
    if pending:
        st.write(f"{len(pending)} pathways awaiting review")
        for p in pending:
            with st.expander(
                f"{p.source_id} — Confidence: {p.confidence_score:.2f} — {len(p.validation_issues)} issues"
            ):
                col_a, col_b = st.columns(2)
                col_a.metric("Confidence", f"{p.confidence_score:.2f}")
                col_b.metric("Issues", len(p.validation_issues))

                if p.validation_issues:
                    for issue in p.validation_issues:
                        st.write(f"- [{issue['severity']}] {issue['category']}: {issue['description']}")

                col_approve, col_reject = st.columns(2)
                with col_approve:
                    if st.button("Approve", key=f"approve_{p.pending_id}"):
                        p.status = "approved"
                        st.success("Approved!")
                        st.rerun()
                with col_reject:
                    if st.button("Reject", key=f"reject_{p.pending_id}"):
                        p.status = "rejected"
                        st.warning("Rejected.")
                        st.rerun()
    else:
        st.info("No pathways pending review.")
except Exception:
    st.info("No pending reviews.")
