import sys
from pathlib import Path
import json
import pandas as pd
import streamlit as st
from collections import Counter

UI_DIR = Path(__file__).resolve().parents[1]
if str(UI_DIR) not in sys.path:
    sys.path.append(str(UI_DIR))

from http_client import get
from theme import apply_theme
from utils.run_helpers import format_run_label, format_eval_type

apply_theme(
    "Results & Analytics",
    "Rich results and analytics for evaluation runs.",
    header_icon=":material/insights:",
)


def tokens_from_trace(trace):
    if not isinstance(trace, dict):
        return 0
    usage = trace.get("usage")
    if isinstance(usage, dict):
        p = int(usage.get("prompt_eval_count") or 0)
        e = int(usage.get("eval_count") or 0)
        if p or e:
            return p + e
    total = 0
    for k, v in trace.items():
        if isinstance(v, (int, float)) and "token" in str(k).lower():
            total += int(v)
        elif isinstance(v, dict):
            total += tokens_from_trace(v)
    return total


def extract_duration(start: str, end: str) -> float:
    try:
        if not start or not end:
            return 0.0
        return (pd.to_datetime(end) - pd.to_datetime(start)).total_seconds()
    except Exception:
        return 0.0


def to_csv(rows):
    return pd.DataFrame(rows).to_csv(index=False)


# ── Data loading ──────────────────────────────────────────────────────────────
runs_resp = get("/runs", params={"limit": 10, "offset": 0}, timeout=20.0)
runs = runs_resp.json() if runs_resp and runs_resp.is_success else []

ds_resp = get("/datasets", timeout=20.0)
datasets_lookup = (
    {d["id"]: d["name"] for d in ds_resp.json()} if ds_resp and ds_resp.is_success else {}
)

# Dataset filter
run_dataset_ids = sorted({r.get("dataset_id") for r in runs if r.get("dataset_id")})
if run_dataset_ids:
    dataset_label_by_id = {
        ds_id: f"{datasets_lookup.get(ds_id, 'unknown_dataset')} ({ds_id[:8]})"
        for ds_id in run_dataset_ids
    }
    dataset_labels = ["All datasets"] + list(dataset_label_by_id.values())
    selected_dataset_label = st.selectbox("Filter results by dataset", options=dataset_labels, index=0)
    if selected_dataset_label != "All datasets":
        selected_dataset_id = next(
            (ds_id for ds_id, lbl in dataset_label_by_id.items() if lbl == selected_dataset_label), None
        )
        if selected_dataset_id:
            runs = [r for r in runs if r.get("dataset_id") == selected_dataset_id]

# ── Per-run aggregation ───────────────────────────────────────────────────────
latencies, token_counts, pass_rates = [], [], []
results_by_run: dict = {}
top_prompts = Counter()
total_items_all = passed_items_all = results_items_all = 0
score_sum_all = 0.0

for r in runs:
    run_id = r.get("id")
    res_resp = get("/results", params={"run_id": run_id, "limit": 200}, timeout=20.0)
    results = res_resp.json() if res_resp and res_resp.is_success else []
    results_by_run[run_id] = results

    latency = extract_duration(r.get("created_at"), r.get("updated_at")) if r.get("created_at") else 0.0
    latencies.append(latency)
    token_counts.append(sum(tokens_from_trace(rr.get("trace") or {}) for rr in results))

    passed_n = sum(1 for rr in results if rr.get("passed") is True)
    total_n  = len(results)
    pass_rates.append(passed_n / total_n if total_n else 0.0)

    passed_items_all  += passed_n
    results_items_all += total_n
    score_sum_all     += sum(float(rr.get("score") or 0.0) for rr in results)
    top_prompts[r.get("prompt_template") or ""] += 1
    total_items_all   += int(r.get("total_items") or 0)

def _avg(xs):
    return sum(xs) / len(xs) if xs else 0

avg_latency   = _avg([l for l in latencies if l])
total_tokens  = int(sum(token_counts))
cost_est      = total_tokens / 1000 * 0.002 if total_tokens else None
completed_n   = sum(1 for r in runs if str(r.get("status")).lower() == "completed")
total_runs    = len(runs)
completion_rt = (completed_n / total_runs * 100) if total_runs else 0
overall_pr    = (passed_items_all / results_items_all * 100) if results_items_all else 0.0
overall_avg   = (score_sum_all / results_items_all) if results_items_all else None

# ── KPI row ───────────────────────────────────────────────────────────────────
m1, m2, m3, m4, m5, m6 = st.columns(6, gap="small")
m1.metric("Avg Latency (s)",    f"{avg_latency:.2f}" if avg_latency > 0 else "N/A")
m2.metric("Total Items",        str(total_items_all))
m3.metric("Est. Cost (USD)",    f"${cost_est:.4f}" if cost_est is not None else "N/A")
m4.metric("Completion Rate",    f"{completion_rt:.0f}%")
m5.metric("Overall Pass Rate",  f"{overall_pr:.1f}%")
m6.metric("Overall Avg Score",  f"{overall_avg:.3f}" if overall_avg is not None else "N/A")

# ── Trend charts ──────────────────────────────────────────────────────────────
st.markdown("---")
st.markdown("#### Trends")
st.caption(
    "**Latency** = `created_at` → `updated_at` wall-clock seconds.  "
    "**Tokens** = heuristic extraction from result traces.  "
    "**Pass rate** = fraction of evaluated items that passed grading per run."
)

chart_col1, chart_col2, chart_col3 = st.columns(3)
with chart_col1:
    if latencies:
        st.markdown("**Latency (s)**")
        st.line_chart(pd.Series(latencies, name="Latency (s)"), height=160)
with chart_col2:
    if token_counts:
        st.markdown("**Tokens per Run**")
        st.bar_chart(pd.Series(token_counts, name="Tokens"), height=160)
with chart_col3:
    if pass_rates:
        st.markdown("**Pass Rate (%)**")
        st.bar_chart(pd.Series([p * 100.0 for p in pass_rates], name="Pass Rate %"), height=160)

# ── Top prompts ───────────────────────────────────────────────────────────────
st.markdown("---")
st.markdown("#### Top Prompts")
for prompt, count in top_prompts.most_common(5):
    display = prompt[:120] + "…" if len(prompt) > 120 else (prompt or "(empty)")
    st.markdown(f"- `{display}` × {count}")

# ── Top failure reasons ───────────────────────────────────────────────────────
st.markdown("---")
st.markdown("#### Top Failure Reasons")
st.caption("For `llm_judge` runs, the grader's `reason` or `error` is surfaced here.")

failure_reasons: Counter = Counter()
for run_id, results in results_by_run.items():
    for rr in results:
        if rr.get("passed") is True:
            continue
        grading = (rr.get("trace") or {}).get("grading") or {}
        label = (str(grading.get("reason") or "") or str(grading.get("error") or "")).strip()
        if label:
            failure_reasons[label[:140] + ("…" if len(label) > 140 else "")] += 1

top_failures = failure_reasons.most_common(5)
if top_failures:
    for reason, count in top_failures:
        st.markdown(f"- {reason}  ×{count}")
else:
    st.info("No failure reasons found (often means non-`llm_judge` runs or no reason metadata returned).")

# ── Per-run detail ────────────────────────────────────────────────────────────
st.markdown("---")
st.markdown("#### Runs Detail")

for idx, r in enumerate(runs):
    run_id  = r.get("id")
    latency = latencies[idx]    if idx < len(latencies)    else 0
    tokens  = token_counts[idx] if idx < len(token_counts) else 0

    with st.expander(
        f"Run {run_id[:12]}… — {datasets_lookup.get(r.get('dataset_id'), 'dataset')} "
        f"| {r.get('model_name')} | {format_eval_type(r.get('eval_type'))}"
    ):
        st.write(f"**Created:** {r.get('created_at')}  **·  Updated:** {r.get('updated_at')}")
        st.write(f"**Status:** {r.get('status')}  **·  Latency:** {latency:.1f}s  **·  Tokens:** {tokens}")

        cfg = r.get("config") or {}
        notes = str(cfg.get("notes") or "").strip()
        if notes:
            st.markdown("**Notes / assumptions**")
            st.write(notes)

        st.json({k: v for k, v in r.items() if k in [
            "id", "dataset_id", "model_name", "eval_type", "prompt_template", "config", "status"
        ]})

        results = results_by_run.get(run_id, [])
        if results:
            st.markdown("**Results**")
            df = pd.DataFrame(results)
            if not df.empty:
                display_cols = ["item_index", "input_text", "model_output", "score", "passed", "created_at"]
                cols_present = [c for c in display_cols if c in df.columns]
                df_display = df[cols_present].rename(columns={
                    "input_text": "Input Text", "model_output": "Model Output",
                    "score": "Score", "passed": "Passed", "created_at": "Created At",
                })
                st.dataframe(df_display, use_container_width=True, hide_index=True)

                if "item_index" in df.columns:
                    item_indices = sorted(set(int(x) for x in df["item_index"].tolist() if x is not None))
                    if item_indices:
                        inspect_idx = st.selectbox(
                            "Inspect result",
                            options=item_indices,
                            format_func=lambda x: f"Item #{x}",
                            key=f"inspect_{run_id}",
                        )
                        selected = next((res for res in results if res.get("item_index") == inspect_idx), None)
                        if selected:
                            trace   = selected.get("trace") or {}
                            grading = trace.get("grading") or {}
                            ic1, ic2, ic3 = st.columns(3)
                            ic1.metric("Score",  str(selected.get("score")))
                            ic2.metric("Passed", "✅ Yes" if selected.get("passed") else "❌ No")
                            ic3.metric("Item",   f"#{inspect_idx}")
                            with st.expander("Trace history"):
                                st.json(trace.get("history") or [])
                            with st.expander("Grading metadata"):
                                st.json(grading)

            ec1, ec2 = st.columns(2)
            with ec1:
                st.download_button(
                    "↓ Export CSV",
                    data=to_csv(results),
                    file_name=f"run_{run_id}_results.csv",
                    mime="text/csv",
                    key=f"csv_{run_id}",
                )
            with ec2:
                st.download_button(
                    "↓ Export JSON",
                    data=json.dumps(results, indent=2),
                    file_name=f"run_{run_id}_results.json",
                    mime="application/json",
                    key=f"json_{run_id}",
                )
        else:
            st.info("No results yet for this run.")