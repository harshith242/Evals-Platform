import asyncio
from concurrent.futures import ThreadPoolExecutor

from temporalio.client import Client
from temporalio.worker import Worker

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
from activities.prompt_activities import call_optimizer_llm, gather_failures, store_optimized_prompt
from activities.tool_activities import run_python_tool, run_webhook_tool
from workflows.eval_workflow import EvalRunWorkflow
from workflows.prompt_workflow import OptimizePromptWorkflow

TASK_QUEUE = "evals-task-queue"


async def main() -> None:
    client = await Client.connect("localhost:7233")
    with ThreadPoolExecutor(max_workers=8) as activity_executor:
        worker = Worker(
            client,
            task_queue=TASK_QUEUE,
            workflows=[EvalRunWorkflow, OptimizePromptWorkflow],
            activities=[
                load_dataset_items,
                fetch_dataset_item,
                fetch_tools,
                prepare_run,
                run_model,
                grade_result,
                save_result,
                update_run_status,
                compute_metrics,
                finalize_run_status,
                run_webhook_tool,
                run_python_tool,
                gather_failures,
                call_optimizer_llm,
                store_optimized_prompt,
            ],
            activity_executor=activity_executor,
        )
        await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
