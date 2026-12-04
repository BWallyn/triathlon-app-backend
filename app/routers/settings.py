from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_session
from app.services import get_settings, missing_settings

router = APIRouter(prefix="/settings", tags=["settings"])


class SettingsIn(BaseModel):
    hr_max: float | None = Field(default=None, gt=100, lt=250)
    hr_rest: float | None = Field(default=None, gt=25, lt=120)
    lthr: float | None = Field(default=None, gt=100, lt=240)
    trimp_b: float | None = Field(default=None, gt=1, lt=3)
    ftp_w: float | None = Field(default=None, gt=50, lt=700)


def _out(s) -> dict:
    return {
        "hr_max": s.hr_max,
        "hr_rest": s.hr_rest,
        "lthr": s.lthr,
        "trimp_b": s.trimp_b,
        "ftp_w": s.ftp_w,
        "missing": missing_settings(s),
    }


@router.get("")
def read_settings(session: Session = Depends(get_session)):
    return _out(get_settings(session))


@router.put("")
def update_settings(body: SettingsIn, session: Session = Depends(get_session)):
    s = get_settings(session)
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    session.commit()
    return _out(s)
