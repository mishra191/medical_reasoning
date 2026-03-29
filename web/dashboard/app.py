"""Streamlit dashboard entry point."""

import streamlit as st

st.set_page_config(
    page_title="Clinical Pathway Analyzer",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("Clinical Pathway Deviation Detection Engine")

st.markdown("""
This system detects deviations from evidence-based clinical guidelines using
**formal reasoning** — Allen's temporal algebra, OWL ontological reasoning,
forward-chaining rules, and graph alignment.

### Available Pathways
- **Sepsis** — CMS SEP-1 early management bundle
- **Stroke** — Acute ischemic stroke (door-to-needle)
- **Diabetes** — Type 2 diabetes initial management

### Navigation
Use the sidebar to navigate between pages:
1. **Analysis** — Run deviation detection on patient events
2. **Visualization** — View timelines, pathway comparisons, and HTML reports
3. **Scenarios** — Browse and run the 32 built-in evaluation scenarios
4. **Benchmark** — Run the full evaluation benchmark and view metrics
""")
