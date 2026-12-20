"""Plan de course : courses et phases de préparation (saisies par l'athlète)."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Phase, PlannedWorkout, Race

router = APIRouter(prefix="/plan", tags=["plan"])


class RaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    race_date: date
    distance: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=2000)
    is_main: bool = False


class PhaseIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    start_day: date
    end_day: date
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _ordered(self):
        if self.end_day < self.start_day:
            raise ValueError("end_day doit être postérieur ou égal à start_day")
        return self


def _race(r: Race) -> dict:
    return {
        "id": r.id,
        "name": r.name,
        "race_date": r.race_date.isoformat(),
        "distance": r.distance,
        "notes": r.notes,
        "is_main": r.is_main,
    }


def _make_main(session: Session, race: Race) -> None:
    """Une seule course principale : les autres repassent en secondaires."""
    session.execute(update(Race).where(Race.id != race.id).values(is_main=False))
    race.is_main = True


def _phase(p: Phase) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "start_day": p.start_day.isoformat(),
        "end_day": p.end_day.isoformat(),
        "notes": p.notes,
    }


def _get(session: Session, model, item_id: int, label: str):
    obj = session.get(model, item_id)
    if obj is None:
        raise HTTPException(404, f"{label} introuvable")
    return obj


# --- Courses -----------------------------------------------------------------------------

@router.get("/races")
def list_races(session: Session = Depends(get_session)):
    return [_race(r) for r in session.scalars(select(Race).order_by(Race.race_date, Race.id))]


@router.post("/races", status_code=201)
def create_race(body: RaceIn, session: Session = Depends(get_session)):
    r = Race(**body.model_dump())
    session.add(r)
    session.flush()
    if r.is_main:
        _make_main(session, r)
    session.commit()
    return _race(r)


@router.put("/races/{race_id}")
def update_race(race_id: int, body: RaceIn, session: Session = Depends(get_session)):
    """Remplace tous les champs de la course (is_main absent = secondaire)."""
    r = _get(session, Race, race_id, "Course")
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    session.flush()
    if r.is_main:
        _make_main(session, r)
    session.commit()
    return _race(r)


@router.post("/races/{race_id}/main")
def set_main_race(race_id: int, session: Session = Depends(get_session)):
    """Désigne cette course comme principale (les autres deviennent secondaires)."""
    r = _get(session, Race, race_id, "Course")
    _make_main(session, r)
    session.commit()
    return _race(r)


@router.delete("/races/{race_id}", status_code=204)
def delete_race(race_id: int, session: Session = Depends(get_session)):
    session.delete(_get(session, Race, race_id, "Course"))
    session.commit()


# --- Phases ------------------------------------------------------------------------------

@router.get("/phases")
def list_phases(session: Session = Depends(get_session)):
    return [_phase(p) for p in session.scalars(select(Phase).order_by(Phase.start_day, Phase.id))]


@router.post("/phases", status_code=201)
def create_phase(body: PhaseIn, session: Session = Depends(get_session)):
    p = Phase(**body.model_dump())
    session.add(p)
    session.commit()
    return _phase(p)


@router.put("/phases/{phase_id}")
def update_phase(phase_id: int, body: PhaseIn, session: Session = Depends(get_session)):
    """Remplace tous les champs de la phase."""
    p = _get(session, Phase, phase_id, "Phase")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    session.commit()
    return _phase(p)


@router.delete("/phases/{phase_id}", status_code=204)
def delete_phase(phase_id: int, session: Session = Depends(get_session)):
    session.delete(_get(session, Phase, phase_id, "Phase"))
    session.commit()


# --- Séances prévues ---------------------------------------------------------------------

class PlannedWorkoutIn(BaseModel):
    day: date
    sport: Literal["swim", "bike", "run", "other"]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


def _workout(w: PlannedWorkout) -> dict:
    return {"id": w.id, "day": w.day.isoformat(), "sport": w.sport, "title": w.title}


@router.get("/workouts")
def list_workouts(
    from_day: date | None = None, to_day: date | None = None, session: Session = Depends(get_session)
):
    q = select(PlannedWorkout).order_by(PlannedWorkout.day, PlannedWorkout.id)
    if from_day:
        q = q.where(PlannedWorkout.day >= from_day)
    if to_day:
        q = q.where(PlannedWorkout.day <= to_day)
    return [_workout(w) for w in session.scalars(q)]


@router.post("/workouts", status_code=201)
def create_workout(body: PlannedWorkoutIn, session: Session = Depends(get_session)):
    w = PlannedWorkout(**body.model_dump())
    session.add(w)
    session.commit()
    return _workout(w)


@router.delete("/workouts/{workout_id}", status_code=204)
def delete_workout(workout_id: int, session: Session = Depends(get_session)):
    session.delete(_get(session, PlannedWorkout, workout_id, "Séance prévue"))
    session.commit()
