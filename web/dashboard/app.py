"""Streamlit dashboard entry point — system overview and status."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dotenv import load_dotenv
load_dotenv()

import streamlit as st

st.set_page_config(
    page_title="Clinical Pathway Analyzer",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("Clinical Pathway Deviation Detection Engine")

# --- System Status ---
st.header("System Status")

col1, col2, col3, col4 = st.columns(4)

# Neo4j Status
with col1:
    try:
        from knowledge_graph.neo4j_connection import Neo4jConnection, NEO4J_AVAILABLE
        if NEO4J_AVAILABLE:
            conn = Neo4jConnection()
            health = conn.health_check()
            if health["status"] == "healthy":
                st.metric("Neo4j", "Connected")

                with conn.get_session() as session:
                    result = session.run("MATCH (n:ClinicalEvent) RETURN count(n) AS cnt")
                    event_count = result.single()["cnt"]
                    result = session.run("MATCH (n:OntologyClass) RETURN count(n) AS cnt")
                    onto_count = result.single()["cnt"]
                    result = session.run("MATCH (n:SNOMEDConcept) RETURN count(n) AS cnt")
                    snomed_count = result.single()["cnt"]

                st.caption(f"{event_count} events | {onto_count} ontology | {snomed_count} SNOMED")
            else:
                st.metric("Neo4j", "Offline")
                st.caption(health.get("reason", "Not connected"))
        else:
            st.metric("Neo4j", "Not Installed")
            st.caption("pip install neo4j")
    except Exception as e:
        st.metric("Neo4j", "Error")
        st.caption(str(e)[:50])

# LLM Status
with col2:
    try:
        from agents.llm_client import LLMClient
        llm = LLMClient()
        if llm.available:
            st.metric("LLM (Claude)", "Available")
            st.caption(f"Model: {llm.model}")
        else:
            st.metric("LLM (Claude)", "No API Key")
            st.caption("Set ANTHROPIC_API_KEY")
    except Exception:
        st.metric("LLM (Claude)", "Error")

# Pathways
with col3:
    try:
        from pathways.pathway_registry import PathwayRegistry
        registry = PathwayRegistry.get_instance()
        pathways = registry.list_pathways()
        st.metric("Pathways", len(pathways))
        st.caption(", ".join(pathways))
    except Exception:
        st.metric("Pathways", "Error")

# MIMIC Progress
with col4:
    try:
        from agents.ingestion.mimic.progress_tracker import ProgressTracker
        tracker = ProgressTracker()
        stats = tracker.get_stats()
        if stats.get("total", 0) > 0:
            completed = stats.get("completed", 0)
            total = stats["total"]
            st.metric("MIMIC Ingestion", f"{completed}/{total}")
            st.caption(f"{stats.get('failed', 0)} failed | {stats.get('pending', 0)} pending")
        else:
            st.metric("MIMIC Ingestion", "Not Started")
            st.caption("Run ingest-mimic to start")
    except Exception:
        st.metric("MIMIC Ingestion", "N/A")

st.divider()

# --- Neo4j Details ---
st.header("Neo4j Database")

try:
    from knowledge_graph.neo4j_connection import Neo4jConnection, NEO4J_AVAILABLE
    if NEO4J_AVAILABLE:
        conn = Neo4jConnection()
        health = conn.health_check()
        if health["status"] == "healthy":
            with conn.get_session() as session:
                labels = {}
                for label in ["ClinicalEvent", "OntologyClass", "SNOMEDConcept",
                              "PathwayMeta", "PatientJourneyMeta"]:
                    result = session.run(f"MATCH (n:{label}) RETURN count(n) AS cnt")
                    labels[label] = result.single()["cnt"]

                result = session.run("MATCH ()-[r]->() RETURN count(r) AS cnt")
                total_rels = result.single()["cnt"]

            col_a, col_b, col_c = st.columns(3)
            with col_a:
                st.metric("Clinical Events", labels.get("ClinicalEvent", 0))
                st.metric("Ontology Classes", labels.get("OntologyClass", 0))
            with col_b:
                st.metric("SNOMED Concepts", labels.get("SNOMEDConcept", 0))
                st.metric("Total Relationships", total_rels)
            with col_c:
                st.metric("Stored Pathways", labels.get("PathwayMeta", 0))
                st.metric("Patient Journeys", labels.get("PatientJourneyMeta", 0))

            # Init button
            st.divider()
            col_init, col_clear = st.columns(2)
            with col_init:
                if st.button("Initialize Neo4j (Seed All Data)", type="primary"):
                    with st.spinner("Initializing Neo4j with ontology, SNOMED, pathways, and sample journeys..."):
                        from scripts.init_neo4j import (
                            create_indexes, sync_ontology, sync_snomed,
                            store_default_pathways, store_sample_journeys,
                        )
                        create_indexes()
                        sync_ontology()
                        sync_snomed()
                        store_default_pathways()
                        store_sample_journeys()
                    st.success("Neo4j initialized successfully!")
                    st.rerun()
            with col_clear:
                if st.button("Clear Neo4j Database", type="secondary"):
                    from scripts.init_neo4j import clear_all
                    clear_all()
                    st.warning("Neo4j database cleared.")
                    st.rerun()
        else:
            st.warning(f"Neo4j is not connected: {health.get('reason', 'Unknown')}")
            st.code("docker-compose up neo4j", language="bash")
    else:
        st.info("Neo4j driver not installed. Install with: `pip install neo4j`")
except Exception as e:
    st.error(f"Error checking Neo4j: {e}")

st.divider()

# --- Navigation Guide ---
st.header("Navigation")
st.markdown("""
| Page | What it does |
|------|-------------|
| **1 - Quick Analysis** | Ad-hoc tool: paste a clinical note or JSON → instant analysis. No setup needed. |
| **2 - Pathway Manager** | Load the "rules" — ingest clinical guidelines from internet into Neo4j (step-by-step wizard) |
| **3 - MIMIC Ingestion** | Load the "reality" — ingest patient discharge notes into Neo4j (step-by-step wizard) |
| **4 - Patient Explorer** | **Main analysis page** — pick patient + pathway → run deviation analysis → visualizations |
| **5 - Scenarios** | Run the 32 built-in evaluation scenarios |
| **6 - Benchmark** | Full evaluation suite with precision/recall/F1 metrics |

**Main workflow:** Page 2 (load pathways) → Page 3 (load patients) → Page 4 (analyze deviations)
""")
