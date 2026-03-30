import asyncio
import json
import time

from temporalio import activity

from activities.contracts import ModelOutput, ToolCall
from models_interface.ollama_client import OllamaClient


@activity.defn
async def run_model(
    history: list[dict],
    model_name: str,
    tools: list[dict],
    generation_params: dict | None = None,
) -> ModelOutput:
    client = OllamaClient(model_name=model_name)
    t0 = time.monotonic()

    task = asyncio.create_task(
        client.complete(history=history, tools=tools, generation_params=generation_params)
    )
    while not task.done():
        activity.heartbeat()
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=5)
        except asyncio.TimeoutError:
            pass

    response = await task
    latency_ms = int((time.monotonic() - t0) * 1000)
    tool_calls = []
    for call in response.get("tool_calls", []):
        fn = call.get("function") or {}
        args = fn.get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = {}
        tool_calls.append(
            ToolCall(
                id=str(call.get("id", "")),
                name=str(fn.get("name", "")),
                args=args if isinstance(args, dict) else {},
            )
        )

    return ModelOutput(
        message={"role": "assistant", "content": response.get("content", "")},
        tool_calls=tool_calls,
        usage=response.get("usage", {}),
        latency_ms=latency_ms,
    )
