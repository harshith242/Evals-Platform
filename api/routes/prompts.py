from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from temporalio.client import Client

from api.dependencies import get_temporal_client
from db.models import EvalRun, PromptVersion
from db.session import get_db
from model_config import ALLOWED_MODELS
from schemas.prompt import PromptOptimizeRequest, PromptOptimizeStartResponse, PromptVersionOut
from workflows.prompt_workflow import OptimizePromptInput, OptimizePromptWorkflow

router = APIRouter(prefix="/runs", tags=["prompts"])
TASK_QUEUE = "evals-task-queue"


def _is_already_started(err: Exception) -> bool:
    return "already started" in str(err).lower()


@router.post("/{run_id}/optimize", response_model=PromptOptimizeStartResponse, status_code=202)
async def optimize_prompt_for_run(
    run_id: str,
    payload: PromptOptimizeRequest,
    db: Session = Depends(get_db),
    temporal: Client = Depends(get_temporal_client),
) -> PromptOptimizeStartResponse:
    run = db.get(EvalRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    if payload.judge_model not in ALLOWED_MODELS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported judge_model '{payload.judge_model}'. Allowed: {ALLOWED_MODELS}",
        )

    workflow_id = f"optimize-{run_id}"
    try:
        await temporal.start_workflow(
            OptimizePromptWorkflow.run,
            OptimizePromptInput(
                run_id=run_id,
                original_prompt=payload.original_prompt,
                judge_model=payload.judge_model,
            ),
            id=workflow_id,
            task_queue=TASK_QUEUE,
        )
    except Exception as err:
        if _is_already_started(err):
            raise HTTPException(status_code=409, detail="Optimization workflow is already running for this run") from err
        raise HTTPException(status_code=502, detail=f"Failed to start optimization workflow: {err}") from err
    return PromptOptimizeStartResponse(workflow_id=workflow_id, run_id=run_id)


@router.get("/{run_id}/prompts/latest", response_model=PromptVersionOut)
def get_latest_prompt_version(run_id: str, db: Session = Depends(get_db)) -> PromptVersionOut:
    prompt_version = (
        db.execute(
            select(PromptVersion)
            .where(PromptVersion.run_id == run_id)
            .order_by(PromptVersion.created_at.desc())
            .limit(1)
        )
        .scalar_one_or_none()
    )
    if prompt_version is None:
        raise HTTPException(status_code=404, detail="No optimized prompt found for run")
    return PromptVersionOut.model_validate(prompt_version)
