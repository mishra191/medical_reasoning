"""Report rendering endpoints — HTML and timeline PNG."""

from __future__ import annotations

import io

import matplotlib
matplotlib.use("Agg")

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse

from visualization.deviation_report import generate_html_report
from visualization.timeline_view import render_timeline
from web.api.dependencies import get_store
from web.api.store import AnalysisStore

router = APIRouter(tags=["reports"])


@router.get("/report/{analysis_id}/html")
def get_html_report(
    analysis_id: str,
    store: AnalysisStore = Depends(get_store),
):
    """Get the deviation report as self-contained HTML."""
    record = store.get(analysis_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    if record.result.report is None:
        raise HTTPException(status_code=400, detail="Analysis had no report")

    html = generate_html_report(record.result.report)
    return HTMLResponse(content=html)


@router.get("/report/{analysis_id}/timeline")
def get_timeline_png(
    analysis_id: str,
    store: AnalysisStore = Depends(get_store),
):
    """Get the patient event timeline as a PNG image."""
    record = store.get(analysis_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    if record.journey is None:
        raise HTTPException(status_code=400, detail="No journey data available for visualization")

    deviations = record.result.report.deviations if record.result.report else None

    buf = io.BytesIO()
    render_timeline(record.journey, deviations=deviations, output_path=buf)
    buf.seek(0)

    return StreamingResponse(buf, media_type="image/png")
