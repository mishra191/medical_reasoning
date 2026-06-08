"""Benchmark page — run evaluation suite and display metrics."""

import streamlit as st
from dotenv import load_dotenv
load_dotenv()

st.header("Evaluation Benchmark")

st.markdown("""
Run the full benchmark across all 32 evaluation scenarios.
Compares **Full System** (temporal + ontological + rules) vs **Rule-Only Baseline**.
""")

if st.button("Run Benchmark", type="primary"):
    with st.spinner("Running benchmark across all scenarios... this may take a moment."):
        from evaluation.benchmark import BenchmarkRunner
        from evaluation.scenarios import load_all_scenarios

        scenarios = load_all_scenarios()
        runner = BenchmarkRunner()

        full_result = runner.run_full_system(scenarios)
        rule_result = runner.run_rule_only_baseline(scenarios)

    st.subheader("Results")

    # Metrics comparison table
    import pandas as pd

    rows = []
    for label, res in [("Full System", full_result), ("Rule-Only Baseline", rule_result)]:
        m = res.metrics
        rows.append({
            "System": label,
            "Precision": f"{m.precision:.3f}",
            "Recall": f"{m.recall:.3f}",
            "F1": f"{m.f1:.3f}",
            "Type Accuracy": f"{m.type_accuracy:.3f}",
            "Severity MAE": f"{m.severity_mae:.3f}",
            "Scenarios": res.scenario_count,
            "Time (s)": f"{res.total_time_seconds:.1f}",
        })

    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)

    # Per-pathway breakdown
    st.subheader("Per-Pathway Breakdown (Full System)")
    from evaluation.results_analyzer import analyze_by_pathway

    pathway_metrics = analyze_by_pathway(full_result)
    pathway_rows = []
    for pathway, m in pathway_metrics.items():
        pathway_rows.append({
            "Pathway": pathway,
            "Precision": f"{m.precision:.3f}",
            "Recall": f"{m.recall:.3f}",
            "F1": f"{m.f1:.3f}",
            "Severity MAE": f"{m.severity_mae:.3f}",
        })
    if pathway_rows:
        st.dataframe(pd.DataFrame(pathway_rows), use_container_width=True, hide_index=True)

    # Per-type breakdown
    st.subheader("Per-Deviation-Type Breakdown")
    from evaluation.results_analyzer import analyze_by_deviation_type

    type_metrics = analyze_by_deviation_type(full_result)
    type_rows = []
    for dtype, stats in type_metrics.items():
        type_rows.append({
            "Type": dtype,
            "Count": stats.get("count", 0),
            "Precision": f"{stats.get('precision', 0):.3f}",
            "Recall": f"{stats.get('recall', 0):.3f}",
            "F1": f"{stats.get('f1', 0):.3f}",
        })
    if type_rows:
        st.dataframe(pd.DataFrame(type_rows), use_container_width=True, hide_index=True)
