import sys
from pathlib import Path

import pandas as pd
import streamlit as st

UI_DIR = Path(__file__).resolve().parents[1]
if str(UI_DIR) not in sys.path:
    sys.path.append(str(UI_DIR))

from http_client import get
from theme import apply_theme
from utils.run_helpers import format_eval_type, format_run_label

apply_theme(
    "Run Comparison",
    "Compare metric deltas between any two evaluation runs.",
    header_icon=":material/compare_arrows:",
)

runs_resp = get("/runs", timeout=20.0)
runs = runs_resp.json() if runs_resp and runs_resp.is_success else []

ds_resp = get("/datasets", timeout=20.0)
datasets_lookup = {d["id"]: d["name"] for d in ds_resp.json()} if ds_resp and ds_resp.is_success else {}

# ── Side-by-side metric comparison ───────────────────────────────────────────
st.markdown("#### Metric Comparison")

run_options = {r["id"]: format_run_label(r, datasets_lookup) for r in runs}
ids = list(run_options.keys())

col1, col2 = st.columns(2)
if len(ids) >= 1:
    run_a_id = col1.selectbox("Baseline Run (A)", ids, format_func=lambda x: run_options[x], key="run_a")
    run_b_id = col2.selectbox(
        "Comparison Run (B)", ids,
        format_func=lambda x: run_options[x],
        key="run_b",
        index=min(1, len(ids) - 1),
    )

    m_a = get(f"/metrics/{run_a_id}", timeout=20.0)
    m_b = get(f"/metrics/{run_b_id}", timeout=20.0)

    if m_a and m_b and m_a.is_success and m_b.is_success:
        ma, mb = m_a.json(), m_b.json()
        metrics = ["accuracy", "pass_rate", "avg_score"]

        # Show each metric as native st.metric with delta
        mc1, mc2, mc3 = st.columns(3, gap="small")
        metric_cols = [mc1, mc2, mc3]
        labels = ["Accuracy", "Pass Rate", "Avg Score"]
        for col, label, key in zip(metric_cols, labels, metrics):
            val_a = ma.get(key, 0) or 0
            val_b = mb.get(key, 0) or 0
            delta = val_b - val_a
            fmt = "{:.1%}" if key in ("accuracy", "pass_rate") else "{:.3f}"
            col.metric(
                label=f"{label}",
                value=fmt.format(val_b),
                delta=f"{delta:+.1%}" if key in ("accuracy", "pass_rate") else f"{delta:+.3f}",
                help=f"Run A: {fmt.format(val_a)}  →  Run B: {fmt.format(val_b)}",
            )

        # Detailed table
        st.markdown("---")
        delta_data = {
            "Metric": metrics,
            "Run A":  [ma.get(m, 0) for m in metrics],
            "Run B":  [mb.get(m, 0) for m in metrics],
            "Delta":  [(mb.get(m, 0) or 0) - (ma.get(m, 0) or 0) for m in metrics],
        }
        df = pd.DataFrame(delta_data)

        def color_delta(val):
            if val > 0:  return "color: #4ade80"
            if val < 0:  return "color: #f87171"
            return ""

        st.dataframe(
            df.style.map(color_delta, subset=["Delta"]),
            use_container_width=True,
            hide_index=True,
        )

    elif m_a and not m_a.is_success:
        st.warning("Metrics not available for Baseline Run (A) — it may have failed before completing.")
    elif m_b and not m_b.is_success:
        st.warning("Metrics not available for Comparison Run (B) — it may have failed before completing.")
    else:
        st.info("Metrics not available for one or both runs.")
else:
    st.info("No runs found yet. Create runs to compare.")

st.markdown("---")

# ── All runs table ────────────────────────────────────────────────────────────
with st.expander("All Runs"):
    if runs:
        summary_rows = [
            {
                "Status":    r["status"].capitalize(),
                "Run ID":    r["id"],
                "Model":     r["model_name"],
                "Eval type": format_eval_type(r["eval_type"]),
                "Items":     r.get("total_items", "—"),
                "Created":   r.get("created_at", "")[:19].replace("T", " "),
            }
            for r in runs
        ]
        status_filter = st.multiselect(
            "Filter by status",
            ["running", "completed", "cancelled", "queued", "failed"],
            default=["running", "completed", "cancelled"],
        )
        summary_df = pd.DataFrame(summary_rows)
        summary_df["_raw"] = [r["status"] for r in runs]
        filtered = summary_df[summary_df["_raw"].isin(status_filter)].drop(columns=["_raw"])
        st.dataframe(filtered, use_container_width=True, hide_index=True)
    else:
        st.info("No runs found yet. Create a run first.")