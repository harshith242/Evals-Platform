from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import EvalResult
from db.session import get_db
from schemas.result import ResultOut

router = APIRouter(prefix="/results", tags=["results"])


@router.get("", response_model=list[ResultOut])
def list_results(
    run_id: str = Query(...),
    limit: int = Query(default=200, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ResultOut]:
    rows = (
        db.execute(
            select(EvalResult)
            .where(EvalResult.run_id == run_id)
            .order_by(EvalResult.item_index.asc())
            .offset(offset)
            .limit(limit)
        )
        .scalars()
        .all()
    )
    return [ResultOut.model_validate(row) for row in rows]
