from temporalio import activity
from sqlalchemy import delete, select

from db.models import DatasetItem, EvalResult, EvalRun, Metric, PromptVersion, Tool
from db.session import SessionLocal


@activity.defn
def load_dataset_items(dataset_id: str) -> list[str]:
    db = SessionLocal()
    try:
        items = (
            db.execute(
                select(DatasetItem.id)
                .where(DatasetItem.dataset_id == dataset_id)
                .order_by(DatasetItem.row_index.asc())
            )
            .scalars()
            .all()
        )
        return list(items)
    finally:
        db.close()


@activity.defn
def fetch_dataset_item(item_id: str) -> dict:
    db = SessionLocal()
    try:
        item = db.get(DatasetItem, item_id)
        if not item:
            raise ValueError(f"Dataset item {item_id} not found")
        return {
            "id": item.id,
            "row_index": item.row_index,
            "input": item.input_text,
            "expected_output": item.expected_output,
            "metadata": item.metadata_json,
        }
    finally:
        db.close()


@activity.defn
def fetch_tools(tool_ids: list[str]) -> list[dict]:
    if not tool_ids:
        return []

    db = SessionLocal()
    try:
        tools = (
            db.execute(select(Tool).where(Tool.id.in_(tool_ids)))
            .scalars()
            .all()
        )
        tool_map = {tool.id: tool for tool in tools}
        # Preserve client-supplied order for deterministic model tool list.
        ordered = [tool_map[tool_id] for tool_id in tool_ids if tool_id in tool_map]
        return [
            {
                "id": tool.id,
                "name": tool.name,
                "description": tool.description or "",
                "execution_type": tool.execution_type,
                "json_schema": tool.json_schema,
                "python_code": tool.python_code,
                "webhook_url": tool.webhook_url,
                "requirements": tool.requirements,
            }
            for tool in ordered
        ]
    finally:
        db.close()


@activity.defn
def prepare_run(
    run_id: str,
    dataset_id: str,
    model_name: str,
    eval_type: str,
    prompt_template: str,
    config: dict,
) -> None:
    db = SessionLocal()
    try:
        run = db.get(EvalRun, run_id)
        if run is None:
            run = EvalRun(
                id=run_id,
                dataset_id=dataset_id,
                model_name=model_name,
                eval_type=eval_type,
                prompt_template=prompt_template,
                config=config,
                status="queued",
            )
            db.add(run)
        else:
            db.execute(delete(EvalResult).where(EvalResult.run_id == run_id))
            db.execute(delete(Metric).where(Metric.run_id == run_id))
            db.execute(delete(PromptVersion).where(PromptVersion.run_id == run_id))
            run.dataset_id = dataset_id
            run.model_name = model_name
            run.eval_type = eval_type
            run.prompt_template = prompt_template
            run.config = config
            run.status = "queued"
            run.processed_items = 0
            run.total_items = 0
        db.commit()
    finally:
        db.close()


@activity.defn
def update_run_status(run_id: str, status: str, processed_items: int, total_items: int) -> None:
    db = SessionLocal()
    try:
        run = db.get(EvalRun, run_id)
        if run is None:
            return
        run.status = status
        run.processed_items = processed_items
        run.total_items = total_items
        db.commit()
    finally:
        db.close()


@activity.defn
def save_result(
    run_id: str,
    item_index: int,
    input_text: str,
    expected_output: str | None,
    model_output: str,
    score: float,
    passed: bool,
    trace: dict,
) -> None:
    db = SessionLocal()
    try:
        result = EvalResult(
            run_id=run_id,
            item_index=item_index,
            input_text=input_text,
            expected_output=expected_output,
            model_output=model_output,
            score=score,
            passed=passed,
            trace=trace,
        )
        db.add(result)
        db.commit()
    finally:
        db.close()
