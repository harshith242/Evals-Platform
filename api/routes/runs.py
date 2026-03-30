import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from temporalio.client import Client, WorkflowFailureError
from temporalio.service import RPCError, RPCStatusCode

from api.dependencies import get_temporal_client
from db.models import Dataset, EvalRun
from db.session import get_db
from model_config import ALLOWED_MODELS
from schemas.run import RunCreate, RunOut, RunProgress
from workflows.eval_workflow import EvalRunInput, EvalRunWorkflow

router = APIRouter(prefix="/runs", tags=["runs"])
TASK_QUEUE = "evals-task-queue"
SUPPORTED_EVAL_TYPES = {"exact_match", "semantic_match", "llm_judge"}


def _handle_temporal_rpc_error(err: RPCError, not_found_detail: str) -> None:
    if err.status == RPCStatusCode.NOT_FOUND:
        raise HTTPException(status_code=404, detail=not_found_detail) from err
    if err.status == RPCStatusCode.UNAVAILABLE:
        raise HTTPException(status_code=503, detail=f"Temporal service unavailable: {err.message}") from err
    raise HTTPException(status_code=502, detail=f"Temporal RPC error: {err.message}") from err


@router.post("", response_model=RunOut, status_code=201)
async def create_run(
    payload: RunCreate,
    db: Session = Depends(get_db),
    temporal: Client = Depends(get_temporal_client),
) -> RunOut:
    dataset = db.execute(select(Dataset).where(Dataset.id == payload.dataset_id)).scalar_one_or_none()
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    if dataset.item_count <= 0:
        raise HTTPException(status_code=400, detail="Dataset contains no items")
    if payload.model_name not in ALLOWED_MODELS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported model_name '{payload.model_name}'. Allowed: {ALLOWED_MODELS}",
        )
    if payload.eval_type not in SUPPORTED_EVAL_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported eval_type '{payload.eval_type}'. Supported values: {sorted(SUPPORTED_EVAL_TYPES)}",
        )
    if payload.eval_type == "llm_judge":
        judge_model = str(payload.config.get("judge_model", "")).strip()
        judge_prompt = str(payload.config.get("judge_prompt", "")).strip()
        if not judge_model or not judge_prompt:
            raise HTTPException(
                status_code=400,
                detail="For llm_judge, config.judge_model and config.judge_prompt are required",
            )
        if judge_model not in ALLOWED_MODELS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported judge_model '{judge_model}'. Allowed: {ALLOWED_MODELS}",
            )

    run_id = str(uuid.uuid4())
    config_dict = payload.config.model_dump()
    run = EvalRun(
        id=run_id,
        dataset_id=payload.dataset_id,
        model_name=payload.model_name,
        eval_type=payload.eval_type,
        prompt_template=payload.prompt_template,
        config=config_dict,
        status="queued",
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    try:
        await temporal.start_workflow(
            EvalRunWorkflow.run,
            EvalRunInput(
                run_id=run_id,
                dataset_id=payload.dataset_id,
                model_name=payload.model_name,
                eval_type=payload.eval_type,
                prompt_template=payload.prompt_template,
                config=payload.config,
            ),
            id=run_id,
            task_queue=TASK_QUEUE,
        )
    except Exception as err:
        run.status = "failed"
        db.commit()
        raise HTTPException(status_code=502, detail=f"Failed to start workflow: {err}") from err
    return RunOut.model_validate(run)


@router.get("", response_model=list[RunOut])
def list_runs(
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> list[RunOut]:
    rows = (
        db.execute(select(EvalRun).order_by(EvalRun.created_at.desc()).offset(offset).limit(limit))
        .scalars()
        .all()
    )
    return [RunOut.model_validate(row) for row in rows]


@router.get("/{run_id}", response_model=RunOut)
def get_run(run_id: str, db: Session = Depends(get_db)) -> RunOut:
    run = db.get(EvalRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return RunOut.model_validate(run)


@router.get("/{run_id}/progress", response_model=RunProgress)
async def get_progress(
    run_id: str,
    temporal: Client = Depends(get_temporal_client),
) -> RunProgress:
    try:
        handle = temporal.get_workflow_handle(run_id)
        progress = await handle.query(EvalRunWorkflow.get_progress)
        return RunProgress.model_validate(progress.__dict__)
    except RPCError as err:
        _handle_temporal_rpc_error(err, "Workflow not found")
    except WorkflowFailureError as err:
        raise HTTPException(status_code=500, detail=f"Workflow failed: {err}") from err
    except RuntimeError as err:
        raise HTTPException(status_code=503, detail=f"Temporal service unavailable: {err}") from err
    except Exception as err:
        raise HTTPException(status_code=500, detail=f"Failed to query workflow progress: {err}") from err


@router.delete("/{run_id}", status_code=204)
async def cancel_run(run_id: str, temporal: Client = Depends(get_temporal_client)) -> None:
    try:
        handle = temporal.get_workflow_handle(run_id)
        await handle.signal(EvalRunWorkflow.cancel_run)
    except RPCError as err:
        _handle_temporal_rpc_error(err, "Workflow not found")
    except RuntimeError as err:
        raise HTTPException(status_code=503, detail=f"Temporal service unavailable: {err}") from err
    except Exception as err:
        raise HTTPException(status_code=500, detail=f"Failed to cancel workflow: {err}") from err
