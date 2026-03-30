import streamlit as st
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
st.set_page_config(
    page_title="Evals Platform",
    page_icon=str(ROOT_DIR / "images" / "evals_icon.png"),
    layout="wide",
)

pg = st.navigation({
    "Overview": [
        st.Page("pages/0_home.py", title="Home", icon=":material/home:", default=True),
    ],
    "Data": [
        st.Page("pages/1_dataset_explorer.py", title="Dataset Explorer", icon=":material/description:"),
    ],
    "Runs": [
        st.Page("pages/2_create_run.py", title="Create Run", icon=":material/play_circle:"),
        st.Page("pages/3_run_dashboard.py", title="Run Dashboard", icon=":material/stacked_bar_chart:"),
        st.Page("pages/4_run_comparison.py", title="Run Comparison", icon=":material/compare_arrows:"),
    ],
    "Optimization": [
        st.Page("pages/5_prompt_optimization.py", title="Prompt Optimization", icon=":material/auto_awesome:"),
        st.Page("pages/6_tool_registry.py", title="Tool Registry", icon=":material/build:"),
    ],
    "Insights": [
        st.Page("pages/7_results_view.py", title="Results & Analytics", icon=":material/insights:"),
    ],
})

pg.run()
