from dataclasses import dataclass
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

from model_config import DEFAULT_MODEL

with workflow.unsafe.imports_passed_through():
    from activities.prompt_activities import call_optimizer_llm, gather_failures, store_optimized_prompt


@dataclass
class OptimizePromptInput:
    run_id: str
    original_prompt: str
    judge_model: str = DEFAULT_MODEL


@workflow.defn
class OptimizePromptWorkflow:
    @workflow.run
    async def run(self, input_data: OptimizePromptInput) -> dict:
        db_retry = RetryPolicy(
            initial_interval=timedelta(seconds=1),
            backoff_coefficient=2.0,
            maximum_interval=timedelta(seconds=5),
            maximum_attempts=3,
        )
        llm_retry = RetryPolicy(
            initial_interval=timedelta(seconds=2),
            backoff_coefficient=2.0,
            maximum_interval=timedelta(seconds=20),
            maximum_attempts=2,
        )
        failures = await workflow.execute_activity(
            gather_failures,
            args=[input_data.run_id, 15],
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=db_retry,
        )
        if not failures:
            return {"run_id": input_data.run_id, "status": "no_failures", "prompt_version_id": None}

        optimized = await workflow.execute_activity(
            call_optimizer_llm,
            args=[input_data.original_prompt, failures, input_data.judge_model, input_data.judge_model],
            start_to_close_timeout=timedelta(minutes=10),
            retry_policy=llm_retry,
        )
        prompt_version_id = await workflow.execute_activity(
            store_optimized_prompt,
            args=[input_data.run_id, input_data.original_prompt, optimized, input_data.judge_model],
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=db_retry,
        )
        return {
            "run_id": input_data.run_id,
            "status": "completed",
            "prompt_version_id": prompt_version_id,
        }
