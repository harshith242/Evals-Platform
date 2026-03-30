import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import Dataset, DatasetItem
from db.session import get_db
from schemas.dataset import DatasetItemOut, DatasetOut, DatasetUploadResponse

router = APIRouter(prefix="/datasets", tags=["datasets"])


@router.post("/upload", response_model=DatasetUploadResponse, status_code=201)
async def upload_dataset_jsonl(
    file: UploadFile = File(...),
    name: str = Form(...),
    description: str | None = Form(default=None),
    expected_output_key: str | None = Form(default=None),
    input_keys_json: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> DatasetUploadResponse:
    if not file.filename.endswith(".jsonl"):
        raise HTTPException(status_code=400, detail="Only .jsonl files are supported")

    raw = await file.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as err:
        raise HTTPException(status_code=400, detail="Invalid UTF-8 encoding in JSONL file") from err

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise HTTPException(status_code=400, detail="JSONL file is empty")

    dataset = Dataset(name=name, description=description)
    db.add(dataset)
    db.flush()

    selected_input_keys: list[str] | None = None
    if input_keys_json:
        try:
            parsed_keys = json.loads(input_keys_json)
        except json.JSONDecodeError as err:
            raise HTTPException(status_code=400, detail="input_keys_json must be valid JSON") from err
        if not isinstance(parsed_keys, list) or not all(isinstance(k, str) for k in parsed_keys):
            raise HTTPException(status_code=400, detail="input_keys_json must be a JSON array of strings")
        selected_input_keys = parsed_keys

    def _stringify_value(value: object) -> str:
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return str(value)

    def _build_input_text(row_obj: dict, keys: list[str]) -> str:
        blocks = [f"{key.upper()}:\n{_stringify_value(row_obj.get(key, ''))}" for key in keys]
        return "\n\n".join(blocks).strip()

    imported = 0
    for row_index, line in enumerate(lines):
        try:
            row = json.loads(line)
        except json.JSONDecodeError as err:
            raise HTTPException(status_code=400, detail=f"Invalid JSON at line {row_index + 1}") from err

        # Support OpenAI/MLX chat format: {"messages": [...]}
        if "messages" in row and "input" not in row:
            messages = row["messages"]
            if not isinstance(messages, list) or not messages:
                raise HTTPException(
                    status_code=400,
                    detail=f"'messages' must be a non-empty list at line {row_index + 1}",
                )
            # Last user turn → input_text; assistant turn → expected_output
            user_msgs = [m for m in messages if isinstance(m, dict) and m.get("role") == "user"]
            asst_msgs = [m for m in messages if isinstance(m, dict) and m.get("role") == "assistant"]
            if not user_msgs:
                raise HTTPException(
                    status_code=400,
                    detail=f"No 'user' message found in 'messages' at line {row_index + 1}",
                )
            input_text = str(user_msgs[-1].get("content", ""))
            expected_output: str | None = str(asst_msgs[-1].get("content", "")) if asst_msgs else None
            # Store the full messages array as metadata for reference
            metadata = row.get("metadata") or {"messages": messages}
        elif "input" in row:
            input_text = str(row["input"])
            expected_output = row.get("expected_output")
            metadata = row.get("metadata", {})
        elif expected_output_key:
            if expected_output_key not in row:
                raise HTTPException(
                    status_code=400,
                    detail=f"Expected output key '{expected_output_key}' not found at line {row_index + 1}",
                )
            row_keys = list(row.keys())
            inferred_input_keys = [k for k in row_keys if k != expected_output_key]
            input_keys = selected_input_keys if selected_input_keys is not None else inferred_input_keys
            if not input_keys:
                raise HTTPException(
                    status_code=400,
                    detail=f"No input keys selected for line {row_index + 1}",
                )
            missing_keys = [k for k in input_keys if k not in row]
            if missing_keys:
                raise HTTPException(
                    status_code=400,
                    detail=f"Input key(s) {missing_keys} missing at line {row_index + 1}",
                )
            input_text = _build_input_text(row, input_keys)
            expected_output = row.get(expected_output_key)
            metadata = row.get("metadata") or {}
            if not isinstance(metadata, dict):
                metadata = {}
            metadata.update(
                {
                    "mapped_expected_output_key": expected_output_key,
                    "mapped_input_keys": input_keys,
                }
            )
        else:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Missing 'input' or 'messages' field at line {row_index + 1}. "
                    "For multi-column JSONL, provide expected_output_key and input_keys_json."
                ),
            )

        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict):
            raise HTTPException(status_code=400, detail=f"'metadata' must be an object at line {row_index + 1}")

        db.add(
            DatasetItem(
                dataset_id=dataset.id,
                row_index=row_index,
                input_text=input_text,
                expected_output=None if expected_output is None else str(expected_output),
                metadata_json=metadata,
            )
        )
        imported += 1

    dataset.item_count = imported
    db.commit()
    db.refresh(dataset)

    return DatasetUploadResponse(dataset=DatasetOut.model_validate(dataset), imported_items=imported)


@router.get("", response_model=list[DatasetOut])
def list_datasets(db: Session = Depends(get_db)) -> list[DatasetOut]:
    records = db.execute(select(Dataset).order_by(Dataset.created_at.desc())).scalars().all()
    return [DatasetOut.model_validate(record) for record in records]


@router.get("/{dataset_id}/items", response_model=list[DatasetItemOut])
def list_dataset_items(
    dataset_id: str,
    limit: int = 10,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> list[DatasetItemOut]:
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    rows = (
        db.execute(
            select(DatasetItem)
            .where(DatasetItem.dataset_id == dataset_id)
            .order_by(DatasetItem.row_index.asc())
            .offset(offset)
            .limit(limit)
        )
        .scalars()
        .all()
    )
    return [DatasetItemOut.model_validate(row) for row in rows]
