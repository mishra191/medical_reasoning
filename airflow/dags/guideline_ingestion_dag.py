"""Airflow DAG for clinical guideline ingestion pipeline.

Fetches clinical guidelines from curated sources, cleans them, creates pathways,
validates quality, scores confidence, and either auto-stores or routes to human review.

Schedule: */5 * * * * (every 5 minutes for testing — switch to @monthly for production)
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

try:
    from airflow import DAG
    from airflow.operators.python import PythonOperator, BranchPythonOperator

    AIRFLOW_AVAILABLE = True
except ImportError:
    AIRFLOW_AVAILABLE = False

# Low threshold for testing — auto-store as much as possible into Neo4j
CONFIDENCE_THRESHOLD = 0.3

default_args = {
    "owner": "clinical_pathways",
    "depends_on_past": False,
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}


def fetch_guidelines(**context):
    """Task: Fetch clinical guidelines from curated sources."""
    from agents.guideline.source_registry import GuidelineSourceRegistry
    from agents.guideline.collection_agent import GuidelineCollectionAgent

    registry = GuidelineSourceRegistry()
    sources = registry.get_sources()

    agent = GuidelineCollectionAgent(staging_dir="airflow/data/staging")
    result = agent.execute(sources)

    if result.failed:
        raise RuntimeError(f"Collection failed: {result.error}")

    # Serialize for XCom
    docs = []
    for doc in result.data:
        docs.append({
            "source_id": doc.source.source_id,
            "source_name": doc.source.name,
            "source_url": doc.source.url,
            "source_type": doc.source.source_type,
            "clinical_domain": doc.source.clinical_domain,
            "content_type": doc.content_type,
            "content_length": len(doc.raw_content),
            "raw_content": doc.raw_content[:50000],  # Cap for XCom
        })
    context["ti"].xcom_push(key="documents", value=docs)
    return len(docs)


def clean_guidelines(**context):
    """Task: Clean raw guideline documents."""
    from agents.guideline.cleaning_agent import GuidelineCleaningAgent
    from agents.guideline.source_registry import FetchedDocument, GuidelineSource
    from agents.llm_client import LLMClient

    docs_data = context["ti"].xcom_pull(task_ids="fetch_guidelines", key="documents")

    # Reconstruct FetchedDocuments
    docs = []
    for d in docs_data:
        source = GuidelineSource(
            source_id=d["source_id"], name=d["source_name"],
            url=d["source_url"], source_type=d["source_type"],
            clinical_domain=d["clinical_domain"],
        )
        docs.append(FetchedDocument(
            source=source, raw_content=d["raw_content"],
            content_type=d["content_type"],
        ))

    agent = GuidelineCleaningAgent(llm_client=LLMClient())
    result = agent.execute(docs)

    if result.failed:
        raise RuntimeError(f"Cleaning failed: {result.error}")

    cleaned = []
    for g in result.data:
        cleaned.append({
            "source_id": g.source.source_id,
            "source_name": g.source.name,
            "source_url": g.source.url,
            "source_type": g.source.source_type,
            "clinical_domain": g.source.clinical_domain,
            "title": g.title,
            "clinical_content": g.clinical_content,
            "sections": g.sections,
            "evidence_level": g.evidence_level,
        })
    context["ti"].xcom_push(key="cleaned", value=cleaned)
    return len(cleaned)


def create_pathways(**context):
    """Task: Create PathwayGraphs from cleaned guidelines."""
    from agents.guideline.pathway_creation_agent import PathwayCreationAgent
    from agents.guideline.source_registry import CleanedGuideline, GuidelineSource
    from agents.llm_client import LLMClient

    cleaned_data = context["ti"].xcom_pull(task_ids="clean_guidelines", key="cleaned")

    agent = PathwayCreationAgent(llm_client=LLMClient())
    pathways = []

    for c in cleaned_data:
        source = GuidelineSource(
            source_id=c["source_id"], name=c["source_name"],
            url=c["source_url"], source_type=c["source_type"],
            clinical_domain=c["clinical_domain"],
        )
        guideline = CleanedGuideline(
            source=source, title=c["title"],
            clinical_content=c["clinical_content"],
            sections=c["sections"], evidence_level=c.get("evidence_level"),
        )

        result = agent.execute(guideline)
        if result.success:
            pathway = result.data
            pathways.append({
                "source_id": c["source_id"],
                "pathway_data": pathway.to_dict(),
                "evidence_level": c.get("evidence_level"),
            })
        else:
            logger.warning(f"Pathway creation failed for {c['source_id']}: {result.error}")

    context["ti"].xcom_push(key="pathways", value=pathways)
    return len(pathways)


def validate_pathways(**context):
    """Task: Validate generated pathways."""
    from agents.guideline.validation_agent import PathwayValidationAgent
    from knowledge_graph.pathway_graph import PathwayGraph

    pathways_data = context["ti"].xcom_pull(task_ids="create_pathways", key="pathways")

    agent = PathwayValidationAgent()
    validated = []

    for p in pathways_data:
        pathway = PathwayGraph("", "")
        pathway.from_dict(p["pathway_data"])

        result = agent.execute({"pathway": pathway})
        if result.success:
            report = result.data
            validated.append({
                "source_id": p["source_id"],
                "pathway_data": p["pathway_data"],
                "evidence_level": p.get("evidence_level"),
                "is_valid": report.is_valid,
                "confidence_score": report.confidence_score,
                "issue_count": len(report.issues),
                "issues": [
                    {"severity": i.severity, "category": i.category, "description": i.description}
                    for i in report.issues
                ],
            })

    context["ti"].xcom_push(key="validated", value=validated)
    return len(validated)


def score_confidence(**context):
    """Task: Compute final confidence scores."""
    from agents.guideline.confidence_scorer import compute_pathway_confidence, evidence_level_to_score
    from agents.guideline.validation_agent import ValidationReport

    validated = context["ti"].xcom_pull(task_ids="validate_pathways", key="validated")

    scored = []
    for v in validated:
        source_quality = evidence_level_to_score(v.get("evidence_level"))
        report = ValidationReport(
            is_valid=v["is_valid"],
            confidence_score=v["confidence_score"],
        )
        final_score = compute_pathway_confidence(report, source_quality)
        v["final_confidence"] = final_score
        scored.append(v)

    context["ti"].xcom_push(key="scored", value=scored)
    return len(scored)


def branch_on_confidence(**context):
    """Branch: route pathways based on confidence score."""
    scored = context["ti"].xcom_pull(task_ids="score_confidence", key="scored")

    auto_approve = []
    needs_review = []

    for s in scored:
        if s["final_confidence"] >= CONFIDENCE_THRESHOLD:
            auto_approve.append(s)
        else:
            needs_review.append(s)

    context["ti"].xcom_push(key="auto_approve", value=auto_approve)
    context["ti"].xcom_push(key="needs_review", value=needs_review)

    tasks = []
    if auto_approve:
        tasks.append("store_pathway")
    if needs_review:
        tasks.append("submit_for_review")

    return tasks if tasks else ["store_pathway"]


def store_pathway(**context):
    """Task: Store approved pathways in Neo4j and register them."""
    from knowledge_graph.graph_factory import _get_backend
    from knowledge_graph.pathway_graph import PathwayGraph

    auto_approve = context["ti"].xcom_pull(task_ids="branch_on_confidence", key="auto_approve") or []

    for p in auto_approve:
        pathway = PathwayGraph("", "")
        pathway.from_dict(p["pathway_data"])

        if _get_backend() == "neo4j":
            from knowledge_graph.neo4j_pathway_graph import Neo4jPathwayGraph
            neo4j_graph = Neo4jPathwayGraph(
                pathway_id=pathway.pathway_id,
                pathway_name=pathway.pathway_name,
            )
            neo4j_graph.save_from_memory(pathway)
            logger.info(f"Stored pathway '{pathway.pathway_id}' in Neo4j")
        else:
            logger.info(f"Pathway '{pathway.pathway_id}' approved (Neo4j not configured)")


def submit_for_review(**context):
    """Task: Submit low-confidence pathways for human review."""
    needs_review = context["ti"].xcom_pull(task_ids="branch_on_confidence", key="needs_review") or []

    for p in needs_review:
        logger.info(
            f"Pathway from {p['source_id']} submitted for review "
            f"(confidence: {p['final_confidence']:.2f})"
        )
    # In production, this would write to a review queue / database


def update_registry(**context):
    """Task: Update the pathway registry with new pathways."""
    from knowledge_graph.graph_factory import _get_backend

    if _get_backend() == "neo4j":
        from pathways.pathway_registry import PathwayRegistry
        registry = PathwayRegistry.get_instance()
        count = registry.register_from_neo4j()
        logger.info(f"Registered {count} new pathways from Neo4j")


# --- DAG Definition ---

if AIRFLOW_AVAILABLE:
    with DAG(
        "guideline_ingestion",
        default_args=default_args,
        description="Ingest clinical guidelines, create and validate pathways",
        schedule_interval="*/5 * * * *",
        start_date=datetime(2025, 1, 1),
        catchup=False,
        tags=["clinical", "guidelines", "pathways"],
    ) as dag:
        t_fetch = PythonOperator(task_id="fetch_guidelines", python_callable=fetch_guidelines)
        t_clean = PythonOperator(task_id="clean_guidelines", python_callable=clean_guidelines)
        t_create = PythonOperator(task_id="create_pathways", python_callable=create_pathways)
        t_validate = PythonOperator(task_id="validate_pathways", python_callable=validate_pathways)
        t_score = PythonOperator(task_id="score_confidence", python_callable=score_confidence)
        t_branch = BranchPythonOperator(task_id="branch_on_confidence", python_callable=branch_on_confidence)
        t_store = PythonOperator(task_id="store_pathway", python_callable=store_pathway)
        t_review = PythonOperator(task_id="submit_for_review", python_callable=submit_for_review)
        t_registry = PythonOperator(
            task_id="update_registry", python_callable=update_registry,
            trigger_rule="none_failed_min_one_success",
        )

        t_fetch >> t_clean >> t_create >> t_validate >> t_score >> t_branch
        t_branch >> [t_store, t_review]
        [t_store, t_review] >> t_registry
