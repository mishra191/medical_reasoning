"""Visualization page — timeline, pathway comparison, HTML report."""

import io

import matplotlib
matplotlib.use("Agg")

import streamlit as st
import streamlit.components.v1 as components

st.header("Visualization")

if "last_result" not in st.session_state:
    st.warning("No analysis results yet. Run an analysis first from the Analysis page.")
    st.stop()

result = st.session_state["last_result"]
pathway = st.session_state.get("last_pathway")
journey = st.session_state.get("last_journey")
report = result.report

tab1, tab2, tab3 = st.tabs(["Timeline", "Pathway Comparison", "HTML Report"])

with tab1:
    if journey is None:
        st.info("No journey data available for timeline.")
    else:
        from visualization.timeline_view import render_timeline

        buf = io.BytesIO()
        deviations = report.deviations if report else None
        render_timeline(journey, deviations=deviations, output_path=buf)
        buf.seek(0)
        st.image(buf, caption="Patient Event Timeline", use_container_width=True)

with tab2:
    if pathway is None or journey is None:
        st.info("Need both pathway and journey data for comparison view.")
    else:
        from visualization.pathway_visualizer import render_comparison

        buf2 = io.BytesIO()
        render_comparison(pathway, journey, output_path=buf2)
        buf2.seek(0)
        st.image(buf2, caption="Expected Pathway vs Actual Journey", use_container_width=True)

with tab3:
    if report is None:
        st.info("No report available.")
    else:
        from visualization.deviation_report import generate_html_report

        html = generate_html_report(report)
        components.html(html, height=800, scrolling=True)
