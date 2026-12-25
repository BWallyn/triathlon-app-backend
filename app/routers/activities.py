from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.fit_parser import parse_fit
from app.models import Activity
from app.services import activity_load, get_settings

router = APIRouter(prefix="/activities", tags=["activities"])

MAX_FILE_BYTES = 30 * 1024 * 1024


def serialize(a: Activity, s) -> dict:
    load, method = activity_load(a, s)
    return {
        "id": a.id,
        "start_time": a.start_time.isoformat() + "Z",
        "sport": a.sport,
        "sub_sport": a.sub_sport,
        "indoor": a.indoor,
        "duration_s": a.duration_s,
        "distance_m": a.distance_m,
        "ascent_m": a.ascent_m,
        "avg_hr": a.avg_hr,
        "max_hr": a.max_hr,
        "avg_power": a.avg_power,
        "norm_power": a.norm_power,
        "decoupling_pct": a.decoupling_pct,
        "decoupling_basis": a.decoupling_basis,
        "rpe": a.rpe,
        "notes": a.notes,
        "load": load,
        "load_method": method,  # estimation, pas une mesure
    }


@router.post("/upload")
async def upload(files: list[UploadFile], session: Session = Depends(get_session)):
    results = []
    for f in files:
        data = await f.read()
        if len(data) > MAX_FILE_BYTES:
            results.append({"file": f.filename, "status": "error", "detail": "Fichier trop volumineux"})
            continue
        try:
            parsed = parse_fit(data)
        except Exception as e:  # fitdecode lève plusieurs types d'erreurs selon la corruption
            results.append({"file": f.filename, "status": "error", "detail": f"FIT illisible : {e}"})
            continue
        if not parsed:
            results.append({"file": f.filename, "status": "error", "detail": "Aucune activité dans ce fichier"})
            continue
        added = dup = 0
        for p in parsed:
            if session.scalar(select(Activity.id).where(Activity.file_hash == p.file_hash)):
                dup += 1
                continue
            session.add(Activity(**p.__dict__))
            added += 1
        session.commit()
        results.append({"file": f.filename, "status": "ok", "added": added, "duplicates": dup})
    return {"results": results}


@router.get("")
def list_activities(
    limit: int = 50,
    offset: int = 0,
    sport: str | None = None,
    from_day: date | None = None,
    to_day: date | None = None,
    session: Session = Depends(get_session),
):
    q = select(Activity).order_by(Activity.start_time.desc()).limit(min(limit, 200)).offset(offset)
    if sport:
        q = q.where(Activity.sport == sport)
    if from_day:
        q = q.where(Activity.start_time >= datetime.combine(from_day, time.min))
    if to_day:
        q = q.where(Activity.start_time < datetime.combine(to_day + timedelta(days=1), time.min))
    s = get_settings(session)
    return [serialize(a, s) for a in session.scalars(q)]


class ActivityPatch(BaseModel):
    rpe: int | None = Field(default=None, ge=1, le=10)
    notes: str | None = Field(default=None, max_length=2000)


@router.patch("/{activity_id}")
def patch_activity(activity_id: int, body: ActivityPatch, session: Session = Depends(get_session)):
    a = session.get(Activity, activity_id)
    if a is None:
        raise HTTPException(404, "Séance introuvable")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(a, k, v)
    session.commit()
    return serialize(a, get_settings(session))


@router.delete("/{activity_id}", status_code=204)
def delete_activity(activity_id: int, session: Session = Depends(get_session)):
    a = session.get(Activity, activity_id)
    if a is None:
        raise HTTPException(404, "Séance introuvable")
    session.delete(a)
    session.commit()
