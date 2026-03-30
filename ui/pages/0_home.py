import sys
from pathlib import Path

import pandas as pd
import streamlit as st

UI_DIR = Path(__file__).resolve().parents[1]
if str(UI_DIR) not in sys.path:
    sys.path.append(str(UI_DIR))

from http_client import get
from theme import apply_theme, STATUS_EMOJI

apply_theme("Evals Platform", "Temporal-powered evaluation orchestration.", header_icon=":material/home:")

# ── Data fetching ─────────────────────────────────────────────────────────────
datasets_resp = get("/datasets", timeout=20.0)
runs_resp = get("/runs", timeout=20.0)

datasets = datasets_resp.json() if datasets_resp and datasets_resp.is_success else []
runs = runs_resp.json() if runs_resp and runs_resp.is_success else []

active_runs    = [r for r in runs if r.get("status") == "running"]
completed_runs = [r for r in runs if r.get("status") == "completed"]
failed_runs    = [r for r in runs if r.get("status") == "failed"]

last_completed = next(iter(completed_runs), None)
last_acc = "—"
if last_completed:
    m = get(f"/metrics/{last_completed['id']}", timeout=20.0)
    if m and m.is_success:
        last_acc = f"{m.json().get('accuracy', 0):.1%}"

# Avg pass rate over last 5 completed runs
pass_rate_str = "—"
recent_completed = completed_runs[:5]
if recent_completed:
    scores = []
    for r in recent_completed:
        m = get(f"/metrics/{r['id']}", timeout=20.0)
        if m and m.is_success:
            scores.append(m.json().get("pass_rate", 0))
    if scores:
        pass_rate_str = f"{sum(scores)/len(scores):.1%}"

# ── KPI metrics row (native st.metric — styled by CSS) ────────────────────────
c1, c2, c3, c4 = st.columns(4, gap="small")
c1.metric("Datasets",      str(len(datasets)))
c2.metric("Active Runs",   str(len(active_runs)))
c3.metric("Last Accuracy", last_acc)
c4.metric("Avg Pass Rate", pass_rate_str)

st.markdown("<br>", unsafe_allow_html=True)

# ── Two-column layout ─────────────────────────────────────────────────────────
left_col, right_col = st.columns([3, 2], gap="large")

with left_col:
    st.markdown("#### Recent Runs")
    if runs:
        rows = []
        for r in runs[:10]:
            s = (r.get("status") or "unknown").lower()
            emoji = STATUS_EMOJI.get(s, "⚫")
            rows.append({
                "":        emoji,
                "Run ID":  str(r.get("id", ""))[:12] + "…",
                "Model":   str(r.get("model_name", "")),
                "Eval":    str(r.get("eval_type", "")),
                "Status":  s.capitalize(),
                "Created": str(r.get("created_at", ""))[:16].replace("T", " "),
            })
        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True, hide_index=True, height=340)
    else:
        st.info("No runs yet. Create your first run below.")

with right_col:
    st.markdown("#### Status Summary")

    status_counts = {
        "Completed": len(completed_runs),
        "Running":   len(active_runs),
        "Failed":    len(failed_runs),
        "Other":     len(runs) - len(completed_runs) - len(active_runs) - len(failed_runs),
    }
    emojis = {"Completed": "🟢", "Running": "🔵", "Failed": "🔴", "Other": "⚪"}

    for label, count in status_counts.items():
        st.metric(f"{emojis[label]} {label}", count)

    if runs:
        st.caption(f"Total runs: {len(runs)}")

# ── Quick actions ─────────────────────────────────────────────────────────────
st.markdown("<br>", unsafe_allow_html=True)
st.markdown("#### Quick Actions")
c1, c2, c3 = st.columns(3, gap="small")
if c1.button("⬆  Upload Dataset", use_container_width=True):
    st.switch_page("pages/1_dataset_explorer.py")
if c2.button("▶  Create Run", use_container_width=True):
    st.switch_page("pages/2_create_run.py")
if c3.button("◫  View Dashboard", use_container_width=True):
    st.switch_page("pages/3_run_dashboard.py")