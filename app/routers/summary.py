from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_session
from app.summary import coach_summary

router = APIRouter(prefix="/summary", tags=["summary"])


@router.get("/coach")
def coach(days: int = 14, end_date: date | None = None, session: Session = Depends(get_session)):
    return {"text": coach_summary(session, max(1, min(days, 60)), end_date)}
