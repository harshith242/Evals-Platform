from pydantic import BaseModel, ConfigDict


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    item_count: int


class DatasetUploadResponse(BaseModel):
    dataset: DatasetOut
    imported_items: int


class DatasetItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    row_index: int
    input_text: str
    expected_output: str | None
    metadata_json: dict
