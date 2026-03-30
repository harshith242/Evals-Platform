import json
import sys
from pathlib import Path

import streamlit as st

UI_DIR = Path(__file__).resolve().parents[1]
if str(UI_DIR) not in sys.path:
    sys.path.append(str(UI_DIR))
ROOT_DIR = UI_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from http_client import get, post
from model_config import ALLOWED_MODELS, DEFAULT_MODEL
from theme import apply_theme
from utils.run_helpers import EVAL_TYPE_LABELS

apply_theme("Create Run", "Build, preview, and launch an evaluation workflow.", header_icon=":material/play_circle:")


BUILTIN_PROMPT_TEMPLATES: dict[str, str] = {
    "Custom": "",
    "Answer the question {{input}}": "Answer the question {{input}}",
    "Give sqlite query given context {{input}}": "Give sqlite query given the below context {{input}}",
    "Summarize input {{input}}": "Summarize the following input:\n\n{{input}}\n\nReturn a concise summary.",
    "Extract key points from {{input}}": "Extract the key points from the following text:\n\n{{input}}\n\nReturn a bullet list.",
}

JUDGE_DEFAULT_TEMPLATE = (
    "You are grading an answer.\n"
    "Input:\n{{input}}\n\n"
    "Expected output:\n{{expected_output}}\n\n"
    "Model output:\n{{model_output}}\n\n"
    "Judge factual correctness, completeness, and relevance."
)

SUPPORTED_EVAL_TYPES = ["exact_match", "semantic_match", "llm_judge"]


def render_prompt_template(tmpl: str, *, input_text: str, expected_output: str | None, model_output: str | None) -> str:
    """
    The backend replaces {{input}} for model prompt rendering.
    For the grader prompt, the backend replaces {{input}}, {{expected_output}}, {{model_output}}.
    """
    out = tmpl or ""
    out = out.replace("{{input}}", input_text or "")
    out = out.replace("{{expected_output}}", expected_output or "")
    out = out.replace("{{model_output}}", model_output or "")
    return out


datasets_resp = get("/datasets", timeout=20.0)
tools_resp = get("/tools", timeout=20.0)

datasets = datasets_resp.json() if datasets_resp and datasets_resp.is_success else []
tools = tools_resp.json() if tools_resp and tools_resp.is_success else []

dataset_label_to_id = {f"{d['name']} ({d['id'][:8]})": d["id"] for d in datasets}
tool_label_to_id = {f"{t['name']} ({t['execution_type']})": t["id"] for t in tools}


# Pull prefill values coming from other pages (prompt optimization + re-run).
prefill = st.session_state.pop("prefill_run_config", {})
prefill_prompt = st.session_state.pop("prefill_prompt", "")

DEFAULT_JUDGE_MODEL = DEFAULT_MODEL

if prefill or prefill_prompt:
    # Starting a new wizard based on an existing run or optimized prompt.
    st.session_state["cr_step"] = 0

    st.session_state["cr_dataset_id"] = prefill.get("dataset_id", "")
    st.session_state["cr_tool_ids"] = prefill.get("tool_ids", []) or []

    st.session_state["cr_model_name"] = prefill.get("model") or prefill.get("model_name") or DEFAULT_MODEL
    st.session_state["cr_eval_type"] = prefill.get("eval_type") or "exact_match"
    st.session_state["cr_prompt_template"] = (
        prefill_prompt
        if prefill_prompt
        else prefill.get("prompt_template", "")
    )

    # Defaults for config fields (pre-fill currently doesn't carry all config values).
    st.session_state["cr_max_iterations"] = prefill.get("max_iterations", 5) or 5
    st.session_state["cr_semantic_threshold"] = prefill.get("semantic_threshold", 0.82) or 0.82
    st.session_state["cr_judge_model"] = prefill.get("judge_model", DEFAULT_JUDGE_MODEL) or DEFAULT_JUDGE_MODEL
    st.session_state["cr_judge_prompt"] = prefill.get("judge_prompt", JUDGE_DEFAULT_TEMPLATE) or JUDGE_DEFAULT_TEMPLATE
    st.session_state["cr_judge_pass_threshold"] = prefill.get("judge_pass_threshold", 0.5) or 0.5
    st.session_state["cr_notes"] = prefill.get("notes", "") or ""
    st.session_state["cr_temperature"] = prefill.get("temperature", 0.7) or 0.7
    st.session_state["cr_top_p"] = prefill.get("top_p", 1.0) or 1.0
    st.session_state["cr_num_predict"] = prefill.get("num_predict", 1024) or 1024
    stop_sequences = prefill.get("stop_sequences") or []
    if isinstance(stop_sequences, list):
        st.session_state["cr_stop_sequences_text"] = "\n".join(str(s).strip() for s in stop_sequences if str(s).strip())
    else:
        st.session_state["cr_stop_sequences_text"] = str(stop_sequences or "")


st.session_state.setdefault("cr_step", 0)
st.session_state.setdefault("cr_dataset_id", "")
st.session_state.setdefault("cr_tool_ids", [])
st.session_state.setdefault("cr_model_name", DEFAULT_MODEL)
st.session_state.setdefault("cr_eval_type", "exact_match")
st.session_state.setdefault("cr_prompt_template", "")

st.session_state.setdefault("cr_max_iterations", 5)
st.session_state.setdefault("cr_semantic_threshold", 0.82)
st.session_state.setdefault("cr_judge_model", DEFAULT_JUDGE_MODEL)
st.session_state.setdefault("cr_judge_prompt", JUDGE_DEFAULT_TEMPLATE)
st.session_state.setdefault("cr_judge_pass_threshold", 0.5)
st.session_state.setdefault("cr_notes", "")
st.session_state.setdefault("cr_temperature", 0.7)
st.session_state.setdefault("cr_top_p", 1.0)
st.session_state.setdefault("cr_num_predict", 1024)
st.session_state.setdefault("cr_stop_sequences_text", "")
st.session_state.setdefault("cr_last_run_id", "")
st.session_state.setdefault("cr_results_ready", False)
st.session_state.setdefault("cr_saved_profiles", [])
st.session_state.setdefault("cr_profile_save_name", "")


step_names = ["Setup", "Parameters", "Preview", "Run", "Results"]
cr_step: int = int(st.session_state["cr_step"])

st.progress((cr_step + 1) / len(step_names), text=f"Step {cr_step + 1}: {step_names[cr_step]}")
st.markdown(f"### {step_names[cr_step]}")


def _step_nav_buttons() -> None:
    cols = st.columns([1, 2, 1])
    with cols[0]:
        if st.button("Back", disabled=(cr_step == 0), use_container_width=True):
            st.session_state["cr_step"] = max(0, cr_step - 1)
            st.rerun()
    with cols[2]:
        if st.button("Next", disabled=(cr_step >= len(step_names) - 2), use_container_width=True):
            st.session_state["cr_step"] = min(len(step_names) - 1, cr_step + 1)
            st.rerun()


if datasets:
    dataset_labels = list(dataset_label_to_id.keys())
else:
    dataset_labels = []

if tools:
    tool_labels = list(tool_label_to_id.keys())
else:
    tool_labels = []


if cr_step == 0:
    # -------------------- Setup --------------------
    if not dataset_labels:
        st.error("No datasets available. Upload a dataset first.")
        st.stop()

    # Derive index from currently selected dataset id.
    dataset_idx = 0
    if st.session_state["cr_dataset_id"] and st.session_state["cr_dataset_id"] in dataset_label_to_id.values():
        for i, _id in enumerate(dataset_label_to_id.values()):
            if _id == st.session_state["cr_dataset_id"]:
                dataset_idx = i
                break

    selected_dataset_label = st.selectbox(
        "Dataset",
        options=dataset_labels,
        index=dataset_idx,
        help="Select the dataset that provides {{input}} (and optionally expected output).",
    )
    st.session_state["cr_dataset_id"] = dataset_label_to_id[selected_dataset_label]

    # Tools are optional; keep tool_ids as backend expects.
    if tool_labels:
        # Convert selected tool ids -> labels for the widget.
        selected_tool_labels = [label for label, tid in tool_label_to_id.items() if tid in st.session_state["cr_tool_ids"]]
        chosen_tool_labels = st.multiselect("Tools (optional)", options=tool_labels, default=selected_tool_labels)
        st.session_state["cr_tool_ids"] = [tool_label_to_id[lbl] for lbl in chosen_tool_labels]
    else:
        st.caption("No tools registered. Tool calling will be skipped for this run.")
        st.session_state["cr_tool_ids"] = []

    st.caption("Next: choose model, evaluation mode, and templates.")
    _step_nav_buttons()


elif cr_step == 1:
    # -------------------- Parameters --------------------
    model_idx = ALLOWED_MODELS.index(st.session_state["cr_model_name"]) if st.session_state["cr_model_name"] in ALLOWED_MODELS else 0
    st.session_state["cr_model_name"] = st.selectbox("Model", options=ALLOWED_MODELS, index=model_idx)

    eval_idx = SUPPORTED_EVAL_TYPES.index(st.session_state["cr_eval_type"]) if st.session_state["cr_eval_type"] in SUPPORTED_EVAL_TYPES else 0
    st.session_state["cr_eval_type"] = st.selectbox(
        "Eval type",
        options=SUPPORTED_EVAL_TYPES,
        index=eval_idx,
        format_func=lambda x: EVAL_TYPE_LABELS.get(x, x),
    )
    st.caption("`semantic_match` uses a fast similarity threshold. `llm_judge` uses a grader model + prompt.")

    st.session_state["cr_max_iterations"] = st.slider(
        "Max tool iterations",
        min_value=1,
        max_value=12,
        value=int(st.session_state["cr_max_iterations"]),
    )

    # Prompt templates (built-ins + custom editor).
    builtin_names = list(BUILTIN_PROMPT_TEMPLATES.keys())
    prompt_template = st.session_state["cr_prompt_template"]
    matching_builtin = next((name for name, value in BUILTIN_PROMPT_TEMPLATES.items() if value and value == prompt_template), "Custom")
    builtin_idx = builtin_names.index(matching_builtin) if matching_builtin in builtin_names else 0

    template_choice = st.selectbox("Template (optional)", options=builtin_names, index=builtin_idx)
    if st.button("Load selected template into editor", use_container_width=True):
        st.session_state["cr_prompt_template"] = BUILTIN_PROMPT_TEMPLATES.get(template_choice, "")
        st.rerun()

    st.session_state["cr_prompt_template"] = st.text_area(
        "Prompt template",
        value=st.session_state["cr_prompt_template"],
        placeholder="e.g. Given the schema:\n{{schema}}\n\nConvert to SQL:\n{{input}}",
        height=160,
    )
    st.caption("Supported template variable for model prompt rendering: `{{input}}` (grader also supports `{{expected_output}}` and `{{model_output}}`).")

    if st.session_state["cr_eval_type"] == "semantic_match":
        st.session_state["cr_semantic_threshold"] = st.slider(
            "Semantic similarity pass threshold",
            min_value=0.0,
            max_value=1.0,
            value=float(st.session_state["cr_semantic_threshold"]),
            step=0.01,
        )

    if st.session_state["cr_eval_type"] == "llm_judge":
        judge_model_idx = ALLOWED_MODELS.index(st.session_state["cr_judge_model"]) if st.session_state["cr_judge_model"] in ALLOWED_MODELS else 0
        st.session_state["cr_judge_model"] = st.selectbox("Grader model", options=ALLOWED_MODELS, index=judge_model_idx)

        st.session_state["cr_judge_prompt"] = st.text_area(
            "Grader prompt template",
            value=st.session_state["cr_judge_prompt"],
            height=210,
        )
        st.caption("Supported grader variables: `{{input}}`, `{{expected_output}}`, `{{model_output}}`.")

        st.session_state["cr_judge_pass_threshold"] = st.slider(
            "LLM judge pass threshold",
            min_value=0.0,
            max_value=1.0,
            value=float(st.session_state["cr_judge_pass_threshold"]),
            step=0.01,
        )

    st.session_state["cr_notes"] = st.text_area(
        "Notes / assumptions (optional)",
        value=st.session_state["cr_notes"],
        height=120,
        placeholder="e.g. Assumptions about the dataset, prompt constraints, or why this config was chosen.",
    )

    with st.expander("Model generation parameters (Ollama)"):
        st.session_state["cr_temperature"] = st.slider(
            "Temperature",
            min_value=0.0,
            max_value=2.0,
            value=float(st.session_state["cr_temperature"]),
            step=0.05,
        )
        st.session_state["cr_top_p"] = st.slider(
            "Top-p",
            min_value=0.0,
            max_value=1.0,
            value=float(st.session_state["cr_top_p"]),
            step=0.05,
        )
        st.session_state["cr_num_predict"] = st.slider(
            "Max tokens (num_predict)",
            min_value=1,
            max_value=1024,
            value=int(st.session_state["cr_num_predict"]),
            step=1,
        )
        st.session_state["cr_stop_sequences_text"] = st.text_area(
            "Stop sequences (one per line or comma-separated)",
            value=st.session_state["cr_stop_sequences_text"],
            height=80,
            placeholder="e.g. \n\n###\n\nEND",
        )

    with st.expander("Evaluation Profile (export/import JSON)"):
        profile_payload = {
            "version": 1,
            "dataset_id": st.session_state["cr_dataset_id"],
            "model_name": st.session_state["cr_model_name"],
            "eval_type": st.session_state["cr_eval_type"],
            "prompt_template": st.session_state["cr_prompt_template"],
            "config": {
                "tool_ids": st.session_state["cr_tool_ids"],
                "max_iterations": st.session_state["cr_max_iterations"],
                "semantic_threshold": st.session_state["cr_semantic_threshold"],
                "judge_model": st.session_state["cr_judge_model"].strip() if st.session_state["cr_judge_model"] else "",
                "judge_prompt": st.session_state["cr_judge_prompt"],
                "judge_pass_threshold": st.session_state["cr_judge_pass_threshold"],
                "notes": st.session_state["cr_notes"],
                "temperature": float(st.session_state["cr_temperature"]),
                "top_p": float(st.session_state["cr_top_p"]),
                "num_predict": int(st.session_state["cr_num_predict"]),
                "stop_sequences": [
                    s.strip()
                    for s in st.session_state["cr_stop_sequences_text"].replace(",", "\n").splitlines()
                    if s.strip()
                ],
            },
        }
        st.text_input(
            "Preset name (session-only)",
            value=st.session_state["cr_profile_save_name"],
            key="cr_profile_save_name",
            placeholder="e.g. Cost-aware run",
        )
        preset_col_save, preset_col_load = st.columns([1, 2])
        with preset_col_save:
            if st.button("Save preset", use_container_width=True):
                preset_name = (st.session_state.get("cr_profile_save_name") or "").strip()
                if not preset_name:
                    st.error("Preset name cannot be empty.")
                else:
                    st.session_state["cr_saved_profiles"] = [
                        p for p in st.session_state.get("cr_saved_profiles", []) if p.get("name") != preset_name
                    ]
                    st.session_state["cr_saved_profiles"].append({"name": preset_name, "payload": profile_payload})
                    st.success(f"Saved preset: {preset_name}")

        with preset_col_load:
            saved_names = [
                p.get("name")
                for p in st.session_state.get("cr_saved_profiles", [])
                if p.get("name")
            ]
            if saved_names:
                selected_name = st.selectbox("Load saved preset", options=saved_names, key="cr_load_preset_select")
                if st.button("Load preset", use_container_width=True):
                    picked = next(
                        (p for p in st.session_state["cr_saved_profiles"] if p.get("name") == selected_name),
                        {},
                    )
                    picked_payload = picked.get("payload") or {}
                    picked_cfg = picked_payload.get("config") or {}

                    st.session_state["cr_dataset_id"] = picked_payload.get("dataset_id", "") or ""
                    st.session_state["cr_model_name"] = picked_payload.get("model_name", DEFAULT_MODEL) or DEFAULT_MODEL
                    st.session_state["cr_eval_type"] = picked_payload.get("eval_type", "exact_match") or "exact_match"
                    st.session_state["cr_prompt_template"] = picked_payload.get("prompt_template", "") or ""

                    st.session_state["cr_tool_ids"] = picked_cfg.get("tool_ids", []) or []
                    st.session_state["cr_max_iterations"] = int(picked_cfg.get("max_iterations", 5) or 5)
                    st.session_state["cr_semantic_threshold"] = float(picked_cfg.get("semantic_threshold", 0.82) or 0.82)
                    st.session_state["cr_judge_model"] = (
                        str(picked_cfg.get("judge_model", DEFAULT_MODEL)).strip() or DEFAULT_MODEL
                    )
                    st.session_state["cr_judge_prompt"] = (
                        str(picked_cfg.get("judge_prompt", JUDGE_DEFAULT_TEMPLATE) or JUDGE_DEFAULT_TEMPLATE)
                    )
                    st.session_state["cr_judge_pass_threshold"] = float(picked_cfg.get("judge_pass_threshold", 0.5) or 0.5)
                    st.session_state["cr_notes"] = str(picked_cfg.get("notes", "") or "")
                    st.session_state["cr_temperature"] = float(picked_cfg.get("temperature", 0.7) or 0.7)
                    st.session_state["cr_top_p"] = float(picked_cfg.get("top_p", 1.0) or 1.0)
                    st.session_state["cr_num_predict"] = int(picked_cfg.get("num_predict", 1024) or 1024)
                    stop_sequences = picked_cfg.get("stop_sequences") or []
                    if isinstance(stop_sequences, list):
                        st.session_state["cr_stop_sequences_text"] = "\n".join(
                            str(s).strip() for s in stop_sequences if str(s).strip()
                        )
                    else:
                        st.session_state["cr_stop_sequences_text"] = str(stop_sequences or "")
                    st.rerun()
            else:
                st.caption("No presets saved yet.")

        col_left, col_right = st.columns([2, 1])

        if st.session_state["cr_dataset_id"]:
            profile_json = json.dumps(profile_payload, indent=2)
            with col_left:
                st.download_button(
                    "Download profile JSON",
                    data=profile_json,
                    file_name="eval_profile.json",
                    mime="application/json",
                    use_container_width=True,
                )
        else:
            with col_left:
                st.info("Select a dataset in the Setup step to enable export.")

        with col_right:
            uploaded = st.file_uploader("Import profile JSON", type=["json"])
            if uploaded is not None and st.button("Apply imported profile", use_container_width=True):
                try:
                    imported = json.loads(uploaded.getvalue().decode("utf-8", errors="ignore"))
                    imported_dataset_id = str(imported.get("dataset_id", "")).strip()
                    imported_model_name = str(imported.get("model_name", "")).strip()
                    imported_eval_type = str(imported.get("eval_type", "")).strip()
                    imported_prompt = str(imported.get("prompt_template", "") or "")
                    imported_cfg = imported.get("config") or {}

                    if not imported_dataset_id:
                        st.error("Profile is missing `dataset_id`.")
                        st.rerun()
                    if imported_model_name not in ALLOWED_MODELS:
                        st.error(f"Unsupported `model_name`: {imported_model_name}")
                        st.rerun()
                    if imported_eval_type not in SUPPORTED_EVAL_TYPES:
                        st.error(f"Unsupported `eval_type`: {imported_eval_type}")
                        st.rerun()

                    st.session_state["cr_dataset_id"] = imported_dataset_id
                    st.session_state["cr_model_name"] = imported_model_name
                    st.session_state["cr_eval_type"] = imported_eval_type
                    st.session_state["cr_prompt_template"] = imported_prompt

                    st.session_state["cr_tool_ids"] = imported_cfg.get("tool_ids", []) or []
                    st.session_state["cr_max_iterations"] = int(imported_cfg.get("max_iterations", 5))
                    st.session_state["cr_semantic_threshold"] = float(imported_cfg.get("semantic_threshold", 0.82))
                    st.session_state["cr_judge_model"] = str(imported_cfg.get("judge_model", DEFAULT_MODEL)).strip() or DEFAULT_MODEL
                    st.session_state["cr_judge_prompt"] = str(imported_cfg.get("judge_prompt", JUDGE_DEFAULT_TEMPLATE) or JUDGE_DEFAULT_TEMPLATE)
                    st.session_state["cr_judge_pass_threshold"] = float(imported_cfg.get("judge_pass_threshold", 0.5))
                    st.session_state["cr_notes"] = str(imported_cfg.get("notes", "") or "")
                    st.session_state["cr_temperature"] = float(imported_cfg.get("temperature", 0.7) or 0.7)
                    st.session_state["cr_top_p"] = float(imported_cfg.get("top_p", 1.0) or 1.0)
                    st.session_state["cr_num_predict"] = int(imported_cfg.get("num_predict", 1024) or 1024)
                    stop_sequences = imported_cfg.get("stop_sequences") or []
                    if isinstance(stop_sequences, list):
                        st.session_state["cr_stop_sequences_text"] = "\n".join(
                            str(s).strip() for s in stop_sequences if str(s).strip()
                        )
                    else:
                        st.session_state["cr_stop_sequences_text"] = str(stop_sequences or "")

                    st.success("Profile imported and applied.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Failed to import profile: {e}")

    _step_nav_buttons()


elif cr_step == 2:
    # -------------------- Preview --------------------
    if not st.session_state["cr_dataset_id"]:
        st.error("Choose a dataset first (Setup step).")
        st.stop()

    dataset_id = st.session_state["cr_dataset_id"]
    st.caption("Preview how `{{input}}` will be injected into your prompt template.")

    with st.spinner("Loading sample dataset items..."):
        items_resp = get(f"/datasets/{dataset_id}/items", params={"limit":3}, timeout=30.0)
    if not items_resp or not items_resp.is_success:
        st.error("Failed to load dataset preview items.")
        st.stop()

    items = items_resp.json() or []
    if not items:
        st.info("Dataset has no items to preview.")
        _step_nav_buttons()
        st.stop()

    first = items[0]
    input_text = str(first.get("input_text", "") or "")
    expected_output = first.get("expected_output")

    rendered_user_prompt = render_prompt_template(
        st.session_state["cr_prompt_template"],
        input_text=input_text,
        expected_output=expected_output,
        model_output=None,
    )

    st.markdown("#### Sample input (first row)")
    st.code(f"Input text:\n{input_text}")
    if expected_output is not None:
        st.code(f"Expected output:\n{expected_output}")

    st.markdown("#### Rendered model prompt (first row)")
    st.code(rendered_user_prompt if rendered_user_prompt else input_text)

    st.divider()

    st.markdown("#### Grading prompt preview (first row, llm_judge only)")
    if st.session_state["cr_eval_type"] == "llm_judge":
        rendered_grader_prompt = render_prompt_template(
            st.session_state["cr_judge_prompt"],
            input_text=input_text,
            expected_output=expected_output,
            model_output="<model_output>",
        )
        st.caption("The grader will receive the model output at runtime; this preview uses a placeholder.")
        st.code(rendered_grader_prompt)
    else:
        if st.session_state["cr_eval_type"] == "semantic_match":
            st.caption(f"Grader logic: compute similarity between model output and expected output; pass if score >= {st.session_state['cr_semantic_threshold']}.")
        elif st.session_state["cr_eval_type"] == "exact_match":
            st.caption("Grader logic: lowercased trimmed exact match between model output and expected output.")
        else:
            st.caption("No grading logic to preview for this eval type.")

    st.divider()
    st.markdown("#### Preview table (sample rows)")
    st.dataframe(items, use_container_width=True, hide_index=True)

    _step_nav_buttons()


elif cr_step == 3:
    # -------------------- Run --------------------
    dataset_id = st.session_state["cr_dataset_id"]
    if not dataset_id:
        st.error("Choose a dataset first (Setup step).")
        st.stop()

    if st.session_state["cr_eval_type"] == "llm_judge":
        if not st.session_state["cr_judge_model"] or not st.session_state["cr_judge_prompt"].strip():
            st.error("For `llm_judge`, grader model and grader prompt are required.")
            st.stop()

    # Quick summary.
    st.markdown("#### Run configuration summary")
    st.json(
        {
            "dataset_id": dataset_id,
            "model_name": st.session_state["cr_model_name"],
            "eval_type": st.session_state["cr_eval_type"],
            "tool_ids": st.session_state["cr_tool_ids"],
            "max_iterations": st.session_state["cr_max_iterations"],
            "semantic_threshold": st.session_state["cr_semantic_threshold"],
            "generation": {
                "temperature": float(st.session_state["cr_temperature"]),
                "top_p": float(st.session_state["cr_top_p"]),
                "num_predict": int(st.session_state["cr_num_predict"]),
                "stop_sequences": [
                    s.strip()
                    for s in st.session_state["cr_stop_sequences_text"].replace(",", "\n").splitlines()
                    if s.strip()
                ],
            },
            "judge_model": st.session_state["cr_judge_model"].strip() if st.session_state["cr_judge_model"] else "",
            "judge_pass_threshold": st.session_state["cr_judge_pass_threshold"],
        }
    )

    if st.button("Start Evaluation", use_container_width=True):
        stop_sequences = [
            s.strip()
            for s in st.session_state["cr_stop_sequences_text"].replace(",", "\n").splitlines()
            if s.strip()
        ]
        payload = {
            "dataset_id": dataset_id,
            "model_name": st.session_state["cr_model_name"],
            "eval_type": st.session_state["cr_eval_type"],
            "prompt_template": st.session_state["cr_prompt_template"],
            "config": {
                "tool_ids": st.session_state["cr_tool_ids"],
                "max_iterations": int(st.session_state["cr_max_iterations"]),
                "semantic_threshold": float(st.session_state["cr_semantic_threshold"]),
                "temperature": float(st.session_state["cr_temperature"]),
                "top_p": float(st.session_state["cr_top_p"]),
                "num_predict": int(st.session_state["cr_num_predict"]),
                "stop_sequences": stop_sequences,
                "judge_model": st.session_state["cr_judge_model"].strip(),
                "judge_prompt": st.session_state["cr_judge_prompt"],
                "judge_pass_threshold": float(st.session_state["cr_judge_pass_threshold"]),
                "notes": st.session_state["cr_notes"],
            },
        }

        response = post("/runs", json=payload, timeout=30.0)
        if response and response.is_success:
            run = response.json()
            st.session_state["last_run_id"] = run["id"]
            st.session_state["cr_last_run_id"] = run["id"]
            st.session_state["cr_results_ready"] = False
            st.success(f"Run created: {run['id']}")
            st.session_state["cr_step"] = 4
            st.rerun()
        elif response:
            st.error(response.text)


elif cr_step == 4:
    # -------------------- Results --------------------
    run_id = st.session_state.get("cr_last_run_id") or ""
    if not run_id:
        st.warning("No run found for this wizard session. Go back to create a run.")
        st.session_state["cr_step"] = 0
        st.rerun()

    st.markdown("#### Run status")
    prog = get(f"/runs/{run_id}/progress", timeout=20.0)
    run = get(f"/runs/{run_id}", timeout=20.0)
    if run and run.is_success:
        run_json = run.json()
        st.json(
            {
                "id": run_json.get("id"),
                "status": run_json.get("status"),
                "model_name": run_json.get("model_name"),
                "eval_type": run_json.get("eval_type"),
                "created_at": str(run_json.get("created_at")),
            }
        )

    if prog and prog.is_success:
        p = prog.json()
        st.metric("Workflow status", p.get("status", ""))
        total = p.get("total", 0)
        processed = p.get("processed", 0)
        passed = p.get("passed", 0)
        if total:
            st.progress(processed / total, text=f"{processed}/{total} processed - {passed} passed")
        col1, col2 = st.columns(2)
        with col1:
            if st.button("◫ Open in Run Dashboard", use_container_width=True):
                st.switch_page("pages/3_run_dashboard.py")
        with col2:
            if st.button("↺ Create Another Run", use_container_width=True):
                st.session_state["cr_step"] = 0
                st.session_state.pop("cr_last_run_id", None)
                st.rerun()
    else:
        # --- NEW LAYOUT: Two buttons ---
        col1, col2 = st.columns(2)
        with col1:
            if st.button("◫ Open in Run Dashboard", use_container_width=True):
                st.switch_page("pages/3_run_dashboard.py")
        with col2:
            if st.button("↺ Create Another Run", use_container_width=True):
                st.session_state["cr_step"] = 0
                st.session_state.pop("cr_last_run_id", None)
                st.rerun()
