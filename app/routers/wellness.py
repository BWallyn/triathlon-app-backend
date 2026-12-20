from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Wellness

router = APIRouter(prefix="/wellness", tags=["wellness"])


class WellnessIn(BaseModel):
    resting_hr: float | None = Field(default=None, gt=25, lt=130)
    hrv_ms: float | None = Field(default=None, gt=0, lt=400)
    sleep_hours: float | None = Field(default=None, ge=0, le=16)
    body_battery: float | None = Field(default=None, ge=0, le=100)
    motivation: int | None = Field(default=None, ge=1, le=5)
    soreness: int | None = Field(default=None, ge=1, le=5)
    sleep_quality: int | None = Field(default=None, ge=1, le=5)
    fatigue: int | None = Field(default=None, ge=1, le=5)
    stress: int | None = Field(default=None, ge=1, le=5)
    notes: str | None = Field(default=None, max_length=2000)


def serialize(w: Wellness) -> dict:
    return {
        "day": w.day.isoformat(),
        "resting_hr": w.resting_hr,
        "hrv_ms": w.hrv_ms,
        "sleep_hours": w.sleep_hours,
        "body_battery": w.body_battery,
        "motivation": w.motivation,
        "soreness": w.soreness,
        "sleep_quality": w.sleep_quality,
        "fatigue": w.fatigue,
        "stress": w.stress,
        "hrv_avg7_ms": w.hrv_avg7_ms,
        "notes": w.notes,
    }


@router.put("/{day}")
def upsert(day: date, body: WellnessIn, session: Session = Depends(get_session)):
    w = session.get(Wellness, day) or Wellness(day=day)
    for k, v in body.model_dump().items():
        setattr(w, k, v)
    session.add(w)
    session.commit()
    return serialize(w)


@router.get("")
def list_wellness(days: int = 30, session: Session = Depends(get_session)):
    since = date.today() - timedelta(days=min(days, 365))
    rows = session.scalars(select(Wellness).where(Wellness.day >= since).order_by(Wellness.day.desc()))
    return [serialize(w) for w in rows]
