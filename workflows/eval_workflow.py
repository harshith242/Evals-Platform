from dataclasses import dataclass, field
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from activities.data_activities import (
        fetch_dataset_item,
        fetch_tools,
        load_dataset_items,
        prepare_run,
        save_result,
        update_run_status,
    )
    from activities.grader_activities import grade_result
    from activities.metrics_activities import compute_metrics, finalize_run_status
    from activities.model_activities import run_model
    from activities.tool_activities import run_python_tool, run_webhook_tool


@dataclass
class EvalRunInput:
    run_id: str
    dataset_id: str
    model_name: str
    eval_type: str
    prompt_template: str = ""
    config: dict = field(default_factory=dict)


@dataclass
class EvalProgress:
    total: int
    processed: int
    passed: int
    status: str


_MODEL_RETRY = RetryPolicy(
    initial_interval=timedelta(seconds=2),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(seconds=30),
    maximum_attempts=3,
)
_GRADER_RETRY = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(seconds=10),
    maximum_attempts=2,
)
_DB_RETRY = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(seconds=5),
    maximum_attempts=3,
)
_WEBHOOK_TOOL_RETRY = RetryPolicy(
    initial_interval=timedelta(seconds=2),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(seconds=20),
    maximum_attempts=2,
)
_PYTHON_TOOL_RETRY = RetryPolicy(maximum_attempts=1)


def _classify_tool_output(output: str) -> tuple[bool, str]:
    if not output.startswith("Tool Execution Error:"):
        return True, "ok"
    lowered = output.lower()
    if "timed out" in lowered:
        return False, "timeout"
    if "dependency install failed" in lowered:
        return False, "dependency_error"
    if "webhook call failed" in lowered:
        return False, "webhook_error"
    return False, "runtime_error"


@workflow.defn
class EvalRunWorkflow:
    def __init__(self) -> None:
        self._cancelled = False
        self._total = 0
        self._processed = 0
        self._passed = 0
        self._status = "queued"

    @workflow.run
    async def run(self, input_data: EvalRunInput) -> str:
        run_id = workflow.info().workflow_id
        self._status = "running"
        max_iterations = int(input_data.config.get("max_iterations", 5))
        generation_config = {
            "temperature": input_data.config.get("temperature", 0.7),
            "top_p": input_data.config.get("top_p", 1.0),
            "num_predict": input_data.config.get("num_predict", 1024),
            "stop_sequences": input_data.config.get("stop_sequences", []) or [],
        }
        try:
            await workflow.execute_activity(
                prepare_run,
                args=[
                    run_id,
                    input_data.dataset_id,
                    input_data.model_name,
                    input_data.eval_type,
                    input_data.prompt_template,
                    input_data.config,
                ],
                start_to_close_timeout=timedelta(seconds=20),
                retry_policy=_DB_RETRY,
            )

            item_ids = await workflow.execute_activity(
                load_dataset_items,
                input_data.dataset_id,
                start_to_close_timeout=timedelta(minutes=2),
                retry_policy=_DB_RETRY,
            )
            self._total = len(item_ids)
            selected_tools = await workflow.execute_activity(
                fetch_tools,
                input_data.config.get("tool_ids", []),
                start_to_close_timeout=timedelta(seconds=20),
                retry_policy=_DB_RETRY,
            )
            model_tools = [
                {
                    "type": "function",
                    "function": {
                        "name": tool["name"],
                        "description": tool["description"],
                        "parameters": tool["json_schema"] or {"type": "object", "properties": {}},
                    },
                }
                for tool in selected_tools
            ]
            tool_by_name = {tool["name"]: tool for tool in selected_tools}
            await workflow.execute_activity(
                update_run_status,
                args=[run_id, "running", self._processed, self._total],
                start_to_close_timeout=timedelta(seconds=15),
                retry_policy=_DB_RETRY,
            )

            for item_id in item_ids:
                if self._cancelled:
                    break

                item = await workflow.execute_activity(
                    fetch_dataset_item,
                    item_id,
                    start_to_close_timeout=timedelta(seconds=20),
                    retry_policy=_DB_RETRY,
                )

                # Apply prompt template if provided (e.g. "You are an expert...\n{{input}}")
                user_content = (
                    input_data.prompt_template.replace("{{input}}", item["input"])
                    if input_data.prompt_template
                    else item["input"]
                )
                history = [{"role": "user", "content": user_content}]
                final_output = ""
                iterations = 0
                while iterations < max_iterations:
                    model_out = await workflow.execute_activity(
                        run_model,
                        args=[history, input_data.model_name, model_tools, generation_config],
                        start_to_close_timeout=timedelta(minutes=2),
                        heartbeat_timeout=timedelta(seconds=15),
                        retry_policy=_MODEL_RETRY,
                    )
                    msg = dict(model_out.message)
                    if model_out.tool_calls:
                        msg["tool_calls"] = [
                            {"type": "function", "function": {"index": i, "name": tc.name, "arguments": tc.args}}
                            for i, tc in enumerate(model_out.tool_calls)
                        ]
                    history.append(msg)
                    if model_out.message.get("content"):
                        final_output = model_out.message["content"]

                    if not model_out.tool_calls:
                        break

                    for call in model_out.tool_calls:
                        tool = tool_by_name.get(call.name)
                        if tool is None:
                            history.append({
                                "role": "tool",
                                "tool_name": call.name,    # ← what Ollama actually expects
                                "content": f"Tool '{call.name}' is not registered for this run",
                            })
                            continue

                        if tool["execution_type"] == "webhook":
                            tool_output = await workflow.execute_activity(
                                run_webhook_tool,
                                args=[tool["webhook_url"], call.args],
                                start_to_close_timeout=timedelta(seconds=45),
                                retry_policy=_WEBHOOK_TOOL_RETRY,
                            )
                        else:
                            tool_output = await workflow.execute_activity(
                                run_python_tool,
                                args=[tool["python_code"] or "", call.args, tool.get("requirements")],
                                start_to_close_timeout=timedelta(seconds=60),
                                retry_policy=_PYTHON_TOOL_RETRY,
                            )
                        #ok, error_type = _classify_tool_output(tool_output)

                        history.append({
                            "role": "tool",
                            "tool_name": call.name,    # ← what Ollama actually expects
                            "content": tool_output,
                        })
                        
                    iterations += 1

                # After the while loop, add a forced final call if we hit the limit:
                if iterations >= max_iterations and not final_output:
                    model_out = await workflow.execute_activity(
                        run_model,
                        args=[history, input_data.model_name, [], generation_config],  # empty tools forces a text response
                        start_to_close_timeout=timedelta(minutes=2),
                        heartbeat_timeout=timedelta(seconds=15),
                        retry_policy=_MODEL_RETRY,
                    )
                    if model_out.message.get("content"):
                        final_output = model_out.message["content"]
                    history.append(dict(model_out.message))
                
                # Replace the trace_history block:
                last_assistant = next(
                    (m for m in reversed(history) if m.get("role") == "assistant"),
                    None,
                )
                trace_history = []
                if history:
                    trace_history = [history[0]]
                    if last_assistant and last_assistant is not history[0]:
                        trace_history.append(last_assistant)

                graded = await workflow.execute_activity(
                    grade_result,
                    args=[
                        input_data.eval_type,
                        final_output,
                        item.get("expected_output"),
                        item["input"],
                        input_data.config,
                    ],
                    start_to_close_timeout=timedelta(seconds=90),
                    retry_policy=_GRADER_RETRY,
                )

                

                await workflow.execute_activity(
                    save_result,
                    args=[
                        run_id,
                        item["row_index"],
                        item["input"],
                        item.get("expected_output"),
                        final_output,
                        graded.score,
                        graded.passed,
                        {
                            "history": trace_history,
                            "usage": model_out.usage,
                            "latency_ms": model_out.latency_ms,
                            "grading": graded.metadata,
                        },
                    ],
                    start_to_close_timeout=timedelta(seconds=30),
                    retry_policy=_DB_RETRY,
                )

                self._processed += 1
                if graded.passed:
                    self._passed += 1

                await workflow.execute_activity(
                    update_run_status,
                    args=[run_id, "running", self._processed, self._total],
                    start_to_close_timeout=timedelta(seconds=15),
                    retry_policy=_DB_RETRY,
                )

            final_status = "cancelled" if self._cancelled else "completed"
            self._status = final_status
            await workflow.execute_activity(
                compute_metrics,
                run_id,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=_DB_RETRY,
            )
            await workflow.execute_activity(
                finalize_run_status,
                args=[run_id, final_status],
                start_to_close_timeout=timedelta(seconds=15),
                retry_policy=_DB_RETRY,
            )
            return final_status
        except Exception:
            self._status = "failed"
            await workflow.execute_activity(
                finalize_run_status,
                args=[run_id, "failed"],
                start_to_close_timeout=timedelta(seconds=15),
                retry_policy=_DB_RETRY,
            )
            raise

    @workflow.signal
    def cancel_run(self) -> None:
        self._cancelled = True

    @workflow.query
    def get_progress(self) -> EvalProgress:
        return EvalProgress(
            total=self._total,
            processed=self._processed,
            passed=self._passed,
            status=self._status,
        )
