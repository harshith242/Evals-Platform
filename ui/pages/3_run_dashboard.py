import sys
import time
from pathlib import Path
import json
import pandas as pd
import streamlit as st

UI_DIR = Path(__file__).resolve().parents[1]
if str(UI_DIR) not in sys.path:
    sys.path.append(str(UI_DIR))

from streamlit_autorefresh import st_autorefresh
from http_client import delete, get
from theme import apply_theme, status_badge_html, STATUS_EMOJI
from utils.run_helpers import format_eval_type, format_run_label, prettify_dataframe_columns

apply_theme(
    "Run Dashboard",
    "Track workflow progress, run metrics, and detailed results.",
    header_icon=":material/stacked_bar_chart:",
)

runs_resp = get("/runs", params={"limit": 200, "offset": 0}, timeout=20.0)
runs = runs_resp.json() if runs_resp and runs_resp.is_success else []

if not runs:
    st.info("No runs found yet. Create a run first.")
    st.stop()

ds_resp = get("/datasets", timeout=20.0)
datasets_lookup = {d["id"]: d["name"] for d in ds_resp.json()} if ds_resp and ds_resp.is_success else {}

dataset_ids = sorted({r.get("dataset_id") for r in runs if r.get("dataset_id")})
if dataset_ids:
    dataset_label_by_id = {
        ds_id: f"{datasets_lookup.get(ds_id, 'unknown_dataset')} ({ds_id[:8]})"
        for ds_id in dataset_ids
    }
    dataset_labels = ["All datasets"] + [dataset_label_by_id[ds_id] for ds_id in dataset_ids]
    selected_dataset_label = st.selectbox("Filter runs by dataset", options=dataset_labels, index=0)
    if selected_dataset_label != "All datasets":
        selected_dataset_id = next(
            (ds_id for ds_id, lbl in dataset_label_by_id.items() if lbl == selected_dataset_label), None
        )
        if selected_dataset_id:
            runs = [r for r in runs if r.get("dataset_id") == selected_dataset_id]


def _parse_dt(value) -> pd.Timestamp | None:
    try:
        if value is None:
            return None
        ts = pd.to_datetime(value)
        return None if pd.isna(ts) else ts
    except Exception:
        return None


def _run_contains_keyword(run: dict, keyword: str) -> bool:
    if not keyword:
        return True
    kw = keyword.strip().lower()
    if not kw:
        return True
    prompt_tmpl = str(run.get("prompt_template") or "")
    cfg = run.get("config") or {}
    judge_prompt = str(cfg.get("judge_prompt") or "")
    return kw in (prompt_tmpl + " " + judge_prompt).lower()


status_options    = sorted({str(r.get("status", "")).lower()  for r in runs if r.get("status")})
model_options     = sorted({str(r.get("model_name", "")).strip() for r in runs if r.get("model_name")})
eval_type_options = sorted({str(r.get("eval_type", "")).strip()  for r in runs if r.get("eval_type")})

created_ts = [t for t in (_parse_dt(r.get("created_at")) for r in runs) if t is not None]
max_created = max(created_ts) if created_ts else None

with st.expander("History filters", expanded=False):
    keyword = st.text_input("Keyword (search prompt + grader prompt)", placeholder="e.g. sqlite, schema", value="")
    selected_models      = st.multiselect("Model",     options=model_options,     default=model_options)
    selected_eval_types  = st.multiselect("Eval type", options=eval_type_options, default=eval_type_options)
    selected_statuses    = st.multiselect("Status",    options=status_options,    default=status_options)
    date_filter_enabled  = st.checkbox("Filter by date range", value=False)
    date_from = date_to  = None
    if date_filter_enabled and max_created is not None:
        date_from = st.date_input("From date", value=(max_created - pd.Timedelta(days=30)).date())
        date_to   = st.date_input("To date",   value=max_created.date())

filtered_runs = [
    r for r in runs
    if (not selected_models     or str(r.get("model_name", "")).strip() in selected_models)
    and (not selected_eval_types or str(r.get("eval_type", "")).strip()  in selected_eval_types)
    and (not selected_statuses   or str(r.get("status", "")).lower()     in selected_statuses)
    and (not (date_filter_enabled and date_from and date_to)
         or ((_parse_dt(r.get("created_at")) is not None)
             and date_from <= _parse_dt(r.get("created_at")).date() <= date_to))
    and _run_contains_keyword(r, keyword)
]

if not filtered_runs:
    st.info("No runs match the selected filters.")
    st.stop()

run_options = {r["id"]: format_run_label(r, datasets_lookup) for r in filtered_runs}
default_run_id = st.session_state.get("last_run_id", "")
default_idx = list(run_options.keys()).index(default_run_id) if default_run_id in run_options else 0

selected_run_id = st.selectbox(
    "Run",
    options=list(run_options.keys()),
    format_func=lambda x: run_options[x],
    index=default_idx,
    help="Runs are listed most recent first (after filtering).",
)
run_id = selected_run_id

col_refresh, _ = st.columns([1, 6])
with col_refresh:
    if st.button("Refresh", use_container_width=True):
        st.rerun()

if not run_id:
    st.stop()

run_r = get(f"/runs/{run_id}", timeout=20.0)
if not run_r:
    st.error("Could not reach API")
    st.stop()
if run_r.status_code != 200:
    st.error("Run not found")
    st.stop()

run = run_r.json()
db_status = run["status"]
metrics_data = None

# ── Run summary strip ─────────────────────────────────────────────────────────
model_display = str(run["model_name"])
eval_display  = format_eval_type(str(run["eval_type"]))

info_col1, info_col2, info_col3, info_col4 = st.columns(4, gap="small")

with info_col1:
    st.metric("Run ID", run_id[:12] + "…")
with info_col2:
    st.metric("Model", model_display)
with info_col3:
    st.metric("Eval Type", eval_display)
with info_col4:
    st.markdown("**Status**")
    st.markdown(status_badge_html(db_status), unsafe_allow_html=True)

# Notes
cfg = run.get("config") or {}
notes = str(cfg.get("notes") or "").strip()
if notes:
    st.info(f"📋 **Notes:** {notes}")

# ── Config audit expander ─────────────────────────────────────────────────────
with st.expander("Run configuration (audit trail)"):
    prompt_template = str(run.get("prompt_template") or "")
    if prompt_template.strip():
        st.caption("Prompt template")
        st.code(prompt_template)

    st.caption("Generation parameters")
    pcol1, pcol2, pcol3 = st.columns(3)
    pcol1.metric("Temperature",  str(cfg.get("temperature", 0.7)))
    pcol2.metric("Top-p",        str(cfg.get("top_p", 1.0)))
    pcol3.metric("Max tokens",   str(cfg.get("num_predict", 1024)))

    st.write(f"**Tool count:** {len(cfg.get('tool_ids') or [])}  ·  **Max iterations:** {cfg.get('max_iterations', 5)}")

    if run.get("eval_type") == "semantic_match":
        st.write(f"**Semantic threshold:** {cfg.get('semantic_threshold', 0.82)}")

    if run.get("eval_type") == "llm_judge":
        st.write(f"**Judge model:** {cfg.get('judge_model', '')}  ·  **Pass threshold:** {cfg.get('judge_pass_threshold', 0.5)}")
        judge_prompt = str(cfg.get("judge_prompt") or "").strip()
        if judge_prompt:
            st.caption("Judge prompt template")
            st.code(judge_prompt)

    stop_sequences = cfg.get("stop_sequences") or []
    if stop_sequences:
        st.caption("Stop sequences")
        st.code(json.dumps(stop_sequences))

# ── Progress / live status ────────────────────────────────────────────────────
prog_r = get(f"/runs/{run_id}/progress", timeout=20.0)

if db_status == "running":
    auto = st.toggle("Auto-refresh every 10s", value=True)
    if auto:
        st_autorefresh(interval=10_000, key="run_refresh")
else:
    st.session_state.pop("run_refresh", None)

st.markdown("---")

if prog_r and prog_r.is_success:
    prog = prog_r.json()
    total   = prog.get("total", 0)
    done    = prog.get("processed", 0)
    passed  = prog.get("passed", 0)
    wf_status = prog.get("status", db_status)

    st.markdown(status_badge_html(wf_status), unsafe_allow_html=True)
    if total:
        pct = done / total
        st.progress(pct, text=f"{done}/{total} processed — {passed} passed ({pct:.0%})")

    if wf_status == "running":
        if st.button("Cancel run"):
            cancel_r = delete(f"/runs/{run_id}", timeout=20.0)
            if cancel_r and cancel_r.status_code == 204:
                st.warning("Cancel signal sent")
        time.sleep(2)
        st.rerun()
else:
    st.markdown(status_badge_html(db_status), unsafe_allow_html=True)
    st.caption(f"No live progress available — workflow is {db_status}.")

    if db_status in ("failed", "cancelled"):
        if st.button("Re-run with same configuration"):
            st.session_state["prefill_run_config"] = {
                "dataset_id":           run.get("dataset_id"),
                "model":                run.get("model_name"),
                "eval_type":            run.get("eval_type"),
                "prompt_template":      run.get("prompt_template"),
                "tool_ids":             (cfg).get("tool_ids", []) or [],
                "max_iterations":       (cfg).get("max_iterations", 5) or 5,
                "semantic_threshold":   (cfg).get("semantic_threshold", 0.82) or 0.82,
                "temperature":          (cfg).get("temperature", 0.7) or 0.7,
                "top_p":                (cfg).get("top_p", 1.0) or 1.0,
                "num_predict":          (cfg).get("num_predict", 1024) or 1024,
                "stop_sequences":       (cfg).get("stop_sequences", []) or [],
                "judge_model":          (cfg).get("judge_model", "") or "",
                "judge_prompt":         (cfg).get("judge_prompt", "") or "",
                "judge_pass_threshold": (cfg).get("judge_pass_threshold", 0.5) or 0.5,
                "notes":                (cfg).get("notes", "") or "",
            }
            st.switch_page("pages/2_create_run.py")

# ── Metrics (completed runs) ──────────────────────────────────────────────────
if db_status == "completed":
    metrics_r = get(f"/metrics/{run_id}", timeout=20.0)
    if metrics_r and metrics_r.is_success:
        m = metrics_r.json()
        metrics_data = m
        st.markdown("---")
        mc1, mc2, mc3 = st.columns(3, gap="small")
        mc1.metric("Accuracy",  f"{m['accuracy'] * 100:.1f}%")
        mc2.metric("Pass Rate", f"{m['pass_rate'] * 100:.1f}%")
        mc3.metric("Avg Score", f"{(m['avg_score'] or 0):.3f}")

# ── Results table ─────────────────────────────────────────────────────────────
results_r = get("/results", params={"run_id": run_id, "limit": 1000}, timeout=30.0)
if results_r and results_r.is_success:
    rows = results_r.json()
    if rows:
        df = pd.DataFrame(rows)
        st.markdown("---")
        mode = st.radio("Show results", ["All", "Failures only"], horizontal=True)
        if mode == "Failures only":
            df = df[df["passed"] == False]

        df_display = df.drop(columns=["trace"], errors="ignore")
        st.dataframe(
            prettify_dataframe_columns(df_display),
            use_container_width=True,
            height=460,
            hide_index=True,
        )

        # ── Export ────────────────────────────────────────────────────────────
        st.markdown("---")
        st.markdown("#### Export")
        ex1, ex2, ex3 = st.columns(3, gap="small")
        with ex1:
            st.download_button(
                "↓  Export CSV",
                data=df_display.to_csv(index=False),
                file_name=f"run_{run_id}_{mode.lower().replace(' ', '_')}.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with ex2:
            st.download_button(
                "↓  Export JSON",
                data=json.dumps(df.to_dict(orient="records"), indent=2, default=str),
                file_name=f"run_{run_id}_{mode.lower().replace(' ', '_')}.json",
                mime="application/json",
                use_container_width=True,
            )
        with ex3:
            bundle = {
                "run": run, "metrics": metrics_data, "export_mode": mode,
                "results": df.to_dict(orient="records"), "exported_at": time.time(),
            }
            st.download_button(
                "↓  Bundle JSON",
                data=json.dumps(bundle, indent=2, default=str),
                file_name=f"run_{run_id}_bundle.json",
                mime="application/json",
                use_container_width=True,
            )

        # ── Debug inspector ───────────────────────────────────────────────────
        st.markdown("---")
        st.markdown("#### Debug Inspector")
        if "item_index" in df.columns and not df.empty:
            item_indices = sorted(set(int(x) for x in df["item_index"].tolist() if x is not None))
            if item_indices:
                inspect_idx = st.selectbox(
                    "Inspect result by item index",
                    options=item_indices,
                    format_func=lambda x: f"Item #{x}",
                    key="dash_inspect_item",
                )
                selected_row = df[df["item_index"] == inspect_idx].iloc[0]
                trace   = selected_row.get("trace") or {}
                grading = trace.get("grading") or {}
                reason  = grading.get("reason") or grading.get("error") or ""

                passed_val = selected_row.get("passed")

                # Simple native layout for inspector result
                res_col1, res_col2, res_col3 = st.columns(3, gap="small")
                res_col1.metric("Result",   "✅ PASS" if passed_val else "❌ FAIL")
                res_col2.metric("Score",    str(selected_row.get("score", "—")))
                res_col3.metric("Item",     f"#{inspect_idx}")

                if reason:
                    st.caption(f"Grader reason: {reason}")

                exp1, exp2, exp3 = st.columns(3)
                with exp1:
                    with st.expander("Input text"):
                        st.code(str(selected_row.get("input_text") or ""))
                with exp2:
                    with st.expander("Expected output"):
                        st.code(str(selected_row.get("expected_output") or "—"))
                with exp3:
                    with st.expander("Model output"):
                        st.code(str(selected_row.get("model_output") or ""))

                with st.expander("Trace history"):
                    st.json(trace.get("history") or [])
                with st.expander("Grading metadata"):
                    st.json(grading)
    else:
        st.info("No results recorded yet for this run.")