import json
import sys
from pathlib import Path

import streamlit as st

UI_DIR = Path(__file__).resolve().parents[1]
if str(UI_DIR) not in sys.path:
    sys.path.append(str(UI_DIR))

from http_client import get, post
from theme import apply_theme

apply_theme(
    "Tool Registry",
    "Register Python and webhook tools available to model tool-calls.",
    header_icon=":material/build:",
)

with st.form("create_tool_form"):
    name = st.text_input("Tool name")
    description = st.text_input("Description")
    execution_type = st.selectbox("Execution type", options=["python", "webhook"])
    if execution_type == "python":
        with st.expander("📖 Python tool examples", expanded=False):
            st.markdown("""
            **Your code must expose a `run(**kwargs)` function. The return value is sent back to the model as a string.**

            ---
            **Example 1 — Simple calculator**
            ```python
            def run(expression: str, **kwargs) -> str:
                try:
                    result = eval(expression, {"__builtins__": {}}, {})
                    return str(result)
                except Exception as e:
                    return f"Error: {e}"
            ```
            JSON Schema:
            ```json
            {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "Math expression to evaluate, e.g. '2 + 2'"}
            },
            "required": ["expression"]
            }
            ```
            """)
    json_schema_raw = st.text_area(
        "JSON schema",
        value='{"type":"object","properties":{},"additionalProperties":true}',
        height=120,
    )
    python_code = st.text_area("Python code (must expose run(**kwargs))", height=180)
    webhook_url = st.text_input("Webhook URL")
    requirements = st.text_area("Python requirements (optional)", height=100)
    submitted = st.form_submit_button("Create Tool", use_container_width=True)

if submitted:
    try:
        schema_obj = json.loads(json_schema_raw)
    except json.JSONDecodeError:
        st.error("JSON schema is invalid JSON")
        st.stop()

    payload = {
        "name": name,
        "description": description or None,
        "execution_type": execution_type,
        "json_schema": schema_obj,
        "python_code": python_code or None,
        "webhook_url": webhook_url or None,
        "requirements": requirements or None,
    }
    response = post("/tools", json=payload, timeout=30.0)
    if response and response.is_success:
        st.success(f"Tool created: {response.json()['id']}")
    elif response:
        st.error(response.text)

st.subheader("Registered Tools")
tools_resp = get("/tools", timeout=20.0)
if tools_resp and tools_resp.is_success:
    tools = tools_resp.json()
    st.dataframe(tools, use_container_width=True)
elif tools_resp:
    st.error(tools_resp.text)