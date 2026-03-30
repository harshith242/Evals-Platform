from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from temporalio.client import Client, Schedule, ScheduleActionStartWorkflow, ScheduleSpec

from api.dependencies import get_temporal_client
from db.models import Dataset
from db.session import get_db
from schemas.schedule import ScheduleCreate, ScheduleOut
from workflows.eval_workflow import EvalRunInput, EvalRunWorkflow

router = APIRouter(prefix="/schedules", tags=["schedules"])
TASK_QUEUE = "evals-task-queue"


@router.post("", response_model=ScheduleOut, status_code=201)
async def create_schedule(
    payload: ScheduleCreate,
    db: Session = Depends(get_db),
    temporal: Client = Depends(get_temporal_client),
) -> ScheduleOut:
    dataset = db.execute(select(Dataset).where(Dataset.id == payload.dataset_id)).scalar_one_or_none()
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    if dataset.item_count <= 0:
        raise HTTPException(status_code=400, detail="Dataset contains no items")

    schedule_id = f"scheduled-eval-{payload.name}"
    run_id = schedule_id

    await temporal.create_schedule(
        schedule_id,
        Schedule(
            action=ScheduleActionStartWorkflow(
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
            ),
            spec=ScheduleSpec(cron_expressions=[payload.cron]),
        ),
    )
    return ScheduleOut(schedule_id=schedule_id, cron=payload.cron, run_id=run_id)


@router.get("", response_model=list[ScheduleOut])
async def list_schedules(temporal: Client = Depends(get_temporal_client)) -> list[ScheduleOut]:
    schedules: list[ScheduleOut] = []
    async for entry in temporal.list_schedules():
        desc = await temporal.get_schedule_handle(entry.id).describe()
        action = desc.schedule.action
        cron = desc.schedule.spec.cron_expressions[0] if desc.schedule.spec.cron_expressions else ""
        run_id = action.id if isinstance(action, ScheduleActionStartWorkflow) else ""
        schedules.append(ScheduleOut(schedule_id=entry.id, cron=cron, run_id=run_id))
    return schedules


@router.delete("/{schedule_id}", status_code=204)
async def delete_schedule(schedule_id: str, temporal: Client = Depends(get_temporal_client)) -> None:
    handle = temporal.get_schedule_handle(schedule_id)
    await handle.delete()
