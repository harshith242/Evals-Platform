import json
import sys
from pathlib import Path

import streamlit as st
from streamlit_autorefresh import st_autorefresh

from utils.run_helpers import format_run_label

UI_DIR = Path(__file__).resolve().parents[1]
if str(UI_DIR) not in sys.path:
    sys.path.append(str(UI_DIR))
ROOT_DIR = UI_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from http_client import get, post
from model_config import ALLOWED_MODELS, DEFAULT_MODEL
from theme import apply_theme

apply_theme(
    "Prompt Optimization",
    "Generate improved prompts from recent run failures.",
    header_icon=":material/auto_awesome:",
)

runs_resp = get("/runs", timeout=20.0)
runs = runs_resp.json() if runs_resp and runs_resp.is_success else []

if not runs:
    st.info("No runs found yet. Create a run first.")
    st.stop()

ds_resp = get("/datasets", timeout=20.0)
datasets_lookup = {d["id"]: d["name"] for d in ds_resp.json()} if ds_resp and ds_resp.is_success else {}

run_options = {
    r["id"]: format_run_label(r, datasets_lookup)
    for r in runs
}

default_run_id = st.session_state.get("last_run_id", "")
default_idx = 0
if default_run_id in run_options:
    default_idx = list(run_options.keys()).index(default_run_id)

selected_run_id = st.selectbox(
    "Run", 
    options=list(run_options.keys()), 
    format_func=lambda x: run_options[x], 
    index=default_idx,
    help="Runs are listed most recent first"
)
run_id = selected_run_id

# Extract the template from the selected run
selected_run = next((r for r in runs if r["id"] == run_id), {})
default_prompt = selected_run.get("prompt_template", "")

original_prompt = st.text_area(
    "Original prompt", 
    value=default_prompt, 
    height=200,
    help="Ensure this template includes your input variables like {{input}} so the optimizer knows how data is injected."
)

judge_model = st.selectbox("Judge/optimizer model", options=ALLOWED_MODELS, index=ALLOWED_MODELS.index(DEFAULT_MODEL))
# Check if currently optimizing
is_optimizing = st.session_state.get("is_optimizing", False)

if is_optimizing:
    st.info("⏳ Optimization workflow is running in the background. Please wait...")

# Disable the button if optimization is in progress
if st.button("Start optimization", disabled=is_optimizing):
    if not run_id.strip() or not original_prompt.strip():
        st.error("Run ID and original prompt are required")
    else:
        check_latest = get(f"/runs/{run_id}/prompts/latest", timeout=10.0)
        baseline_id = check_latest.json().get("id") if check_latest and check_latest.is_success else None
        st.session_state["baseline_prompt_id"] = baseline_id
        response = post(
            f"/runs/{run_id}/optimize",
            json={"original_prompt": original_prompt, "judge_model": judge_model},
            timeout=30.0,
        )
        if response and response.is_success:
            st.success("Optimization workflow started")
            # Set flag to trigger auto-refresh and reload the page
            st.session_state["is_optimizing"] = True
            import time
            st.session_state["opt_start_time"] = time.time()
            time.sleep(1.5) 
            st.rerun()
        elif response:
            st.error(response.text)

if run_id:
    # --- ADDED REFRESH CONTROLS ---
    # --- REFRESH CONTROLS ---
    col_refresh, _ = st.columns([1, 5])
    with col_refresh:
        if st.button("Refresh", use_container_width=True):
            st.rerun()
    
    # Auto-refresh only while optimizing
    if is_optimizing:
        st_autorefresh(interval=5000, key="opt_refresh")
    # ------------------------------

    latest = get(f"/runs/{run_id}/prompts/latest", timeout=20.0)
    
    # --- COMPLETION CHECK ---
    # If a NEW prompt ID appears that doesn't match our baseline, optimization is done!
    if is_optimizing:
        import time
        elapsed_seconds = time.time() - st.session_state.get("opt_start_time", time.time())
        
        # 1. Check for timeout (600 seconds = 10 minutes)
        if elapsed_seconds > 600:
            st.session_state.pop("is_optimizing", None)
            st.session_state.pop("baseline_prompt_id", None)
            st.session_state.pop("opt_start_time", None)
            st.error("Optimization timed out (took longer than 10 minutes). The background workflow may have failed.")
            time.sleep(3)
            st.rerun()
            
        # 2. Check for success (New prompt ID found)
        elif latest and latest.is_success:
            current_id = latest.json().get("id")
            if current_id != st.session_state.get("baseline_prompt_id"):
                st.session_state.pop("is_optimizing", None)
                st.session_state.pop("baseline_prompt_id", None)
                st.session_state.pop("opt_start_time", None)
                st.success("Optimization complete!")
                time.sleep(2)
                st.rerun()

    if latest and latest.is_success:
        payload = latest.json()
        payload = latest.json()
        optimized_prompt = payload.get("optimized_prompt", "")
        
        if optimized_prompt:
            st.subheader("Latest Optimized Prompt")
            st.caption(f"Source model: {payload['source_model']}")
            with st.container(border=True):
                st.markdown(optimized_prompt)
            
            col1, col2 = st.columns([1, 2])
            if col1.button("Use in new run"):
                st.session_state["prefill_prompt"] = optimized_prompt
                # prefill dataset context from the run we selected so everything matches
                selected_run = next((r for r in runs if r["id"] == run_id), None)
                if selected_run:
                    st.session_state["prefill_run_config"] = {"dataset_id": selected_run.get("dataset_id")}
                st.switch_page("pages/2_create_run.py")
            col2.caption("This will pre-fill the prompt template on the Create Run page.")