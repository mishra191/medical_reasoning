"""Lightweight DAG that checks for guideline source updates daily.

If changes are detected, triggers the main guideline_ingestion DAG.

Schedule: @daily
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

try:
    from airflow import DAG
    from airflow.operators.python import PythonOperator
    from airflow.operators.trigger_dagrun import TriggerDagRunOperator

    AIRFLOW_AVAILABLE = True
except ImportError:
    AIRFLOW_AVAILABLE = False

default_args = {
    "owner": "clinical_pathways",
    "depends_on_past": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}


def check_for_updates(**context):
    """Check curated sources for updates using HTTP HEAD requests."""
    from agents.guideline.source_registry import GuidelineSourceRegistry
    from agents.guideline.collection_agent import GuidelineUpdateChecker

    registry = GuidelineSourceRegistry()
    sources = registry.get_sources()

    updated = GuidelineUpdateChecker.check_for_updates(sources)

    context["ti"].xcom_push(key="updated_count", value=len(updated))
    context["ti"].xcom_push(
        key="updated_sources",
        value=[s.source_id for s in updated],
    )

    if updated:
        logger.info(f"Found {len(updated)} updated sources: {[s.source_id for s in updated]}")
        return True
    else:
        logger.info("No updates detected")
        return False


if AIRFLOW_AVAILABLE:
    with DAG(
        "guideline_update_check",
        default_args=default_args,
        description="Daily check for clinical guideline updates",
        schedule_interval="*/5 * * * *",
        start_date=datetime(2025, 1, 1),
        catchup=False,
        tags=["clinical", "guidelines", "monitoring"],
    ) as dag:
        t_check = PythonOperator(
            task_id="check_for_updates",
            python_callable=check_for_updates,
        )

        t_trigger = TriggerDagRunOperator(
            task_id="trigger_ingestion",
            trigger_dag_id="guideline_ingestion",
            wait_for_completion=False,
        )

        t_check >> t_trigger
