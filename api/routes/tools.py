from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from db.models import Dataset, Tool
from db.session import get_db
from schemas.tool import ToolCreate, ToolOut, ToolUpdate

router = APIRouter(prefix="/tools", tags=["tools"])


def _validate_tool_payload(payload: ToolCreate | ToolUpdate, execution_type: str) -> None:
    if execution_type == "python" and not payload.python_code:
        raise HTTPException(status_code=400, detail="python_code is required for python tools")
    if execution_type == "webhook" and not payload.webhook_url:
        raise HTTPException(status_code=400, detail="webhook_url is required for webhook tools")


@router.post("", response_model=ToolOut, status_code=201)
def create_tool(payload: ToolCreate, db: Session = Depends(get_db)) -> ToolOut:
    _validate_tool_payload(payload, payload.execution_type)

    if payload.dataset_id:
        dataset = db.execute(select(Dataset).where(Dataset.id == payload.dataset_id)).scalar_one_or_none()
        if dataset is None:
            raise HTTPException(status_code=404, detail="Dataset not found")

    tool = Tool(
        name=payload.name,
        description=payload.description,
        execution_type=payload.execution_type,
        json_schema=payload.json_schema,
        python_code=payload.python_code,
        webhook_url=str(payload.webhook_url) if payload.webhook_url else None,
        requirements=payload.requirements,
        dataset_id=payload.dataset_id,
    )
    db.add(tool)
    try:
        db.commit()
    except IntegrityError as err:
        db.rollback()
        raise HTTPException(status_code=409, detail="Tool name already exists") from err

    db.refresh(tool)
    return ToolOut.model_validate(tool)


@router.get("", response_model=list[ToolOut])
def list_tools(db: Session = Depends(get_db)) -> list[ToolOut]:
    tools = db.execute(select(Tool).order_by(Tool.created_at.desc())).scalars().all()
    return [ToolOut.model_validate(tool) for tool in tools]


@router.get("/{tool_id}", response_model=ToolOut)
def get_tool(tool_id: str, db: Session = Depends(get_db)) -> ToolOut:
    tool = db.get(Tool, tool_id)
    if tool is None:
        raise HTTPException(status_code=404, detail="Tool not found")
    return ToolOut.model_validate(tool)


@router.patch("/{tool_id}", response_model=ToolOut)
def update_tool(tool_id: str, payload: ToolUpdate, db: Session = Depends(get_db)) -> ToolOut:
    tool = db.get(Tool, tool_id)
    if tool is None:
        raise HTTPException(status_code=404, detail="Tool not found")

    if payload.dataset_id:
        dataset = db.execute(select(Dataset).where(Dataset.id == payload.dataset_id)).scalar_one_or_none()
        if dataset is None:
            raise HTTPException(status_code=404, detail="Dataset not found")

    data = payload.model_dump(exclude_unset=True)
    if "webhook_url" in data:
        data["webhook_url"] = str(data["webhook_url"]) if data["webhook_url"] else None

    merged_execution_type = tool.execution_type
    _validate_tool_payload(
        ToolCreate(
            name=tool.name,
            description=data.get("description", tool.description),
            execution_type=merged_execution_type,
            json_schema=data.get("json_schema", tool.json_schema),
            python_code=data.get("python_code", tool.python_code),
            webhook_url=data.get("webhook_url", tool.webhook_url),
            requirements=data.get("requirements", tool.requirements),
            dataset_id=data.get("dataset_id", tool.dataset_id),
        ),
        merged_execution_type,
    )

    for key, value in data.items():
        setattr(tool, key, value)

    db.commit()
    db.refresh(tool)
    return ToolOut.model_validate(tool)


@router.delete("/{tool_id}", status_code=204)
def delete_tool(tool_id: str, db: Session = Depends(get_db)) -> None:
    tool = db.get(Tool, tool_id)
    if tool is None:
        raise HTTPException(status_code=404, detail="Tool not found")
    db.delete(tool)
    db.commit()
