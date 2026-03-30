import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

UI_DIR = Path(__file__).resolve().parents[1]
if str(UI_DIR) not in sys.path:
    sys.path.append(str(UI_DIR))

from http_client import get, post
from theme import apply_theme, panel_metric
from utils.run_helpers import prettify_dataframe_columns

apply_theme(
    "Dataset Explorer",
    "Upload JSONL data and inspect available datasets.",
    header_icon=":material/description:",
)

left, right = st.columns([2, 1])
with left:
    name = st.text_input("Dataset name")
with right:
    description = st.text_input("Description (optional)")
uploaded = st.file_uploader("Upload JSONL", type=["jsonl"])

expected_output_key: str | None = None
selected_input_keys: list[str] | None = None

if uploaded is not None:
    raw_text = uploaded.getvalue().decode("utf-8", errors="ignore")
    sample_line = next((line.strip() for line in raw_text.splitlines() if line.strip()), "")
    sample_row: dict | None = None
    if sample_line:
        try:
            candidate = json.loads(sample_line)
            if isinstance(candidate, dict):
                sample_row = candidate
        except json.JSONDecodeError:
            sample_row = None

    if sample_row:
        sample_keys = list(sample_row.keys())
        is_native_format = "input" in sample_row or "messages" in sample_row
        if not is_native_format and len(sample_keys) >= 2:
            default_output_key = "gold" if "gold" in sample_keys else sample_keys[-1]
            with st.popover("Map JSONL columns"):
                st.caption("Select which column is expected output for evaluation.")
                expected_output_key = st.selectbox(
                    "Expected output column",
                    options=sample_keys,
                    index=sample_keys.index(default_output_key),
                )
                default_input_keys = [k for k in sample_keys if k != expected_output_key]
                selected_input_keys = st.multiselect(
                    "Input columns (will be concatenated into {input})",
                    options=sample_keys,
                    default=default_input_keys,
                )
                if selected_input_keys:
                    preview_parts = []
                    for key in selected_input_keys:
                        value = sample_row.get(key, "")
                        value_text = json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else str(value)
                        preview_parts.append(f"{key.upper()}:\n{value_text}")
                    st.code("\n\n".join(preview_parts))

submitted = st.button("Upload Dataset", use_container_width=True)

if submitted:
    if not name.strip() or uploaded is None:
        st.error("Dataset name and JSONL file are required")
    else:
        files = {"file": (uploaded.name, uploaded.getvalue(), "application/json")}
        data = {"name": name.strip(), "description": description.strip() or None}
        if expected_output_key:
            data["expected_output_key"] = expected_output_key
            data["input_keys_json"] = json.dumps(selected_input_keys or [])
        response = post("/datasets/upload", files=files, data=data, timeout=60.0)
        if response and response.is_success:
            payload = response.json()
            st.success(f"Imported {payload['imported_items']} items into dataset {payload['dataset']['id']}")
        elif response:
            st.error(response.text)

st.subheader("Available Datasets")
list_response = get("/datasets", timeout=20.0)
if list_response and list_response.is_success:
    datasets = list_response.json()
    panel_metric("Datasets", str(len(datasets)), "Total currently available")
    st.dataframe(prettify_dataframe_columns(pd.DataFrame(datasets)), use_container_width=True, hide_index=True)
    if datasets:
        with st.expander("Copy dataset IDs"):
            st.code(json.dumps([d["id"] for d in datasets], indent=2))
        
        st.subheader("Data Preview")
        dataset_names = {d["id"]: d["name"] for d in datasets}
        
        selected_preview_id = st.selectbox(
            "Select dataset to preview",
            options=list(dataset_names.keys()),
            format_func=lambda x: dataset_names[x]
        )
        
        if selected_preview_id:
            with st.spinner("Loading preview..."):
                items_r = get(f"/datasets/{selected_preview_id}/items", params={"limit": 10}, timeout=20.0)
            
            if items_r and items_r.is_success:
                preview_rows = items_r.json()
                if preview_rows:
                    preview_df = prettify_dataframe_columns(pd.DataFrame(preview_rows))
                    st.dataframe(preview_df, use_container_width=True, hide_index=True)
                    st.caption(f"Showing first {len(preview_rows)} of {dataset_names[selected_preview_id]} rows")
                else:
                    st.info("No records found for this dataset.")
            elif items_r:
                st.error(f"Failed to load dataset preview: {items_r.text}")
            else:
                st.error("Failed to load dataset preview: API request did not complete")
