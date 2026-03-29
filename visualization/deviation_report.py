"""Structured deviation report generation (text and HTML)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from knowledge_graph.graph_models import Deviation, DeviationReport, DeviationType


SEVERITY_LABELS = {
    (0.0, 0.3): "LOW",
    (0.3, 0.5): "MODERATE",
    (0.5, 0.7): "HIGH",
    (0.7, 1.0): "CRITICAL",
}


def severity_label(score: float) -> str:
    for (lo, hi), label in SEVERITY_LABELS.items():
        if lo <= score <= hi:
            return label
    return "CRITICAL" if score > 0.7 else "UNKNOWN"


def generate_text_report(report: DeviationReport) -> str:
    """Generate a structured text report from a DeviationReport."""
    lines = []
    lines.append("=" * 70)
    lines.append("  CLINICAL PATHWAY DEVIATION REPORT")
    lines.append("=" * 70)
    lines.append(f"  Patient ID:       {report.patient_id}")
    lines.append(f"  Pathway:          {report.pathway_id}")
    lines.append(f"  Compliance Score: {report.overall_compliance_score:.1%}")
    lines.append(f"  Status:           {'COMPLIANT' if report.is_compliant else 'NON-COMPLIANT'}")
    lines.append(f"  Total Deviations: {len(report.deviations)}")
    lines.append("")

    if not report.deviations:
        lines.append("  No deviations detected. Patient journey follows expected pathway.")
        lines.append("=" * 70)
        return "\n".join(lines)

    # Group by severity
    critical = [d for d in report.deviations if d.severity >= 0.7]
    high = [d for d in report.deviations if 0.5 <= d.severity < 0.7]
    moderate = [d for d in report.deviations if 0.3 <= d.severity < 0.5]
    low = [d for d in report.deviations if d.severity < 0.3]

    for group, label, deviations in [
        ("CRITICAL", critical, critical),
        ("HIGH", high, high),
        ("MODERATE", moderate, moderate),
        ("LOW", low, low),
    ]:
        if not deviations:
            continue
        lines.append(f"  --- {group} SEVERITY ({len(deviations)}) ---")
        for dev in deviations:
            lines.append(f"  [{dev.deviation_type.value}] Severity: {dev.severity:.2f}")
            lines.append(f"    {dev.explanation}")
            if dev.expected_event:
                lines.append(f"    Expected: {dev.expected_event.description}")
            if dev.actual_event:
                lines.append(f"    Actual:   {dev.actual_event.description}")
                if dev.actual_event.timestamp:
                    lines.append(f"    Time:     {dev.actual_event.timestamp.strftime('%Y-%m-%d %H:%M')}")
            if dev.causal_factors:
                lines.append(f"    Causes:   {', '.join(dev.causal_factors)}")
            lines.append("")

    if report.summary:
        lines.append("  --- SUMMARY ---")
        lines.append(f"  {report.summary}")
        lines.append("")

    if report.metadata:
        lines.append("  --- METADATA ---")
        for k, v in report.metadata.items():
            lines.append(f"  {k}: {v}")

    lines.append("=" * 70)
    return "\n".join(lines)


def generate_html_report(report: DeviationReport) -> str:
    """Generate an HTML report from a DeviationReport."""
    status_color = "#4CAF50" if report.is_compliant else "#F44336"
    status_text = "COMPLIANT" if report.is_compliant else "NON-COMPLIANT"

    html_parts = [
        "<!DOCTYPE html>",
        "<html><head>",
        "<style>",
        "body { font-family: 'Segoe UI', sans-serif; max-width: 900px; margin: 0 auto; padding: 20px; }",
        "h1 { color: #333; border-bottom: 2px solid #2196F3; padding-bottom: 10px; }",
        ".metric { display: inline-block; padding: 10px 20px; margin: 5px; border-radius: 8px; }",
        ".deviation { border-left: 4px solid; padding: 10px 15px; margin: 10px 0; background: #f9f9f9; }",
        ".critical { border-color: #D32F2F; } .high { border-color: #FF9800; }",
        ".moderate { border-color: #FFC107; } .low { border-color: #4CAF50; }",
        ".tag { padding: 2px 8px; border-radius: 4px; font-size: 0.85em; font-weight: bold; }",
        "</style></head><body>",
        "<h1>Clinical Pathway Deviation Report</h1>",
        f"<div class='metric' style='background: #E3F2FD'>Patient: <b>{report.patient_id}</b></div>",
        f"<div class='metric' style='background: #E8F5E9'>Pathway: <b>{report.pathway_id}</b></div>",
        f"<div class='metric' style='background: {status_color}22; color: {status_color}'>",
        f"Status: <b>{status_text}</b></div>",
        f"<div class='metric' style='background: #FFF3E0'>",
        f"Compliance: <b>{report.overall_compliance_score:.1%}</b></div>",
        "<hr>",
    ]

    if not report.deviations:
        html_parts.append("<p>No deviations detected.</p>")
    else:
        for dev in sorted(report.deviations, key=lambda d: -d.severity):
            sev = severity_label(dev.severity)
            css_class = sev.lower()
            html_parts.extend([
                f"<div class='deviation {css_class}'>",
                f"<span class='tag' style='background: {status_color}22'>{dev.deviation_type.value}</span>",
                f" <span class='tag' style='background: #eee'>Severity: {dev.severity:.2f}</span>",
                f"<p>{dev.explanation}</p>",
            ])
            if dev.expected_event:
                html_parts.append(f"<p><small>Expected: {dev.expected_event.description}</small></p>")
            if dev.actual_event:
                html_parts.append(f"<p><small>Actual: {dev.actual_event.description}</small></p>")
            html_parts.append("</div>")

    if report.summary:
        html_parts.append(f"<h3>Summary</h3><p>{report.summary}</p>")

    html_parts.append("</body></html>")
    return "\n".join(html_parts)


def save_report(
    report: DeviationReport,
    output_path: Path,
    format: str = "text",
) -> None:
    """Save a deviation report to file.

    Args:
        report: DeviationReport to save.
        output_path: Output file path.
        format: 'text' or 'html'.
    """
    if format == "html":
        content = generate_html_report(report)
    else:
        content = generate_text_report(report)

    output_path.write_text(content)
