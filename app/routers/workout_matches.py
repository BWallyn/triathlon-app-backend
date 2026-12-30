"""Rapprochement entre séances planifiées et activités réalisées."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Activity, PlannedWorkout, WorkoutActivityMatch

router = APIRouter(prefix="/plan/matches", tags=["workout matches"])
LOCAL_TZ = ZoneInfo("Europe/Paris")


def _local_day(value: datetime) -> date:
    # Les timestamps Activity sont stockés en UTC, sans tzinfo dans la DB.
    aware = value.replace(tzinfo=UTC) if value.tzinfo is None else value
    return aware.astimezone(LOCAL_TZ).date()


def _match_dict(match: WorkoutActivityMatch, workout: PlannedWorkout, activity: Activity) -> dict:
    return {
        "id": match.id,
        "planned_workout_id": match.planned_workout_id,
        "activity_id": match.activity_id,
        "method": match.method,
        "confidence": match.confidence,
        "status": match.status,
        "created_at": match.created_at.isoformat() + "Z",
        "planned_workout": {
            "day": workout.day.isoformat(),
            "sport": workout.sport,
            "title": workout.title,
        },
        "activity": {
            "start_time": activity.start_time.isoformat() + "Z",
            "sport": activity.sport,
            "duration_s": activity.duration_s,
            "distance_m": activity.distance_m,
            "indoor": activity.indoor,
        },
    }


def _suggestion(workout: PlannedWorkout, activity: Activity) -> dict:
    duration_target = (workout.target_duration_min or 0) * 60
    duration_delta_pct = (
        abs(activity.duration_s - duration_target) / duration_target
        if duration_target > 0 else None
    )
    # La date et le sport sont des critères obligatoires. La durée ne sert qu'au classement.
    confidence = 0.85 if duration_delta_pct is None else max(
        0.50, 0.95 - min(duration_delta_pct, 1.0) * 0.35
    )
    return {
        "planned_workout_id": workout.id,
        "activity_id": activity.id,
        "confidence": round(confidence, 2),
        "planned_workout": {
            "day": workout.day.isoformat(),
            "sport": workout.sport,
            "title": workout.title,
            "target_duration_min": workout.target_duration_min,
            "target_distance_m": workout.target_distance_m,
        },
        "activity": {
            "start_time": activity.start_time.isoformat() + "Z",
            "sport": activity.sport,
            "duration_s": activity.duration_s,
            "distance_m": activity.distance_m,
            "indoor": activity.indoor,
        },
    }


class MatchIn(BaseModel):
    planned_workout_id: int = Field(gt=0)
    activity_id: int = Field(gt=0)
    method: str = Field(default="manual", pattern="^(manual|automatic)$")
    confidence: float | None = Field(default=None, ge=0, le=1)


class RejectIn(BaseModel):
    planned_workout_id: int = Field(gt=0)
    activity_id: int = Field(gt=0)


@router.get("/suggestions")
def list_suggestions(
    from_day: date,
    to_day: date,
    session: Session = Depends(get_session),
):
    if to_day < from_day:
        raise HTTPException(422, "to_day doit être postérieur ou égal à from_day")

    workouts = list(session.scalars(
        select(PlannedWorkout)
        .where(
            PlannedWorkout.day >= from_day,
            PlannedWorkout.day <= to_day,
            PlannedWorkout.status == "planned",
        )
        .order_by(PlannedWorkout.day, PlannedWorkout.id)
    ))
    activities = list(session.scalars(
        select(Activity).order_by(Activity.start_time)
    ))
    matches = list(session.scalars(select(WorkoutActivityMatch)))
    confirmed_workouts = {m.planned_workout_id for m in matches if m.status == "confirmed"}
    confirmed_activities = {m.activity_id for m in matches if m.status == "confirmed"}
    rejected_pairs = {
        (m.planned_workout_id, m.activity_id)
        for m in matches if m.status == "rejected"
    }

    result = []
    for workout in workouts:
        if workout.id in confirmed_workouts:
            continue
        candidates = [
            activity for activity in activities
            if activity.id not in confirmed_activities
            and activity.sport == workout.sport
            and _local_day(activity.start_time) == workout.day
            and (workout.id, activity.id) not in rejected_pairs
        ]
        candidates.sort(key=lambda a: (
            abs(a.duration_s - (workout.target_duration_min or 0) * 60)
            if workout.target_duration_min else 0,
            a.id,
        ))
        for activity in candidates[:3]:
            result.append(_suggestion(workout, activity))
    return result


@router.get("")
def list_matches(
    from_day: date | None = None,
    to_day: date | None = None,
    session: Session = Depends(get_session),
):
    q = (
        select(WorkoutActivityMatch, PlannedWorkout, Activity)
        .join(PlannedWorkout, PlannedWorkout.id == WorkoutActivityMatch.planned_workout_id)
        .join(Activity, Activity.id == WorkoutActivityMatch.activity_id)
        .where(WorkoutActivityMatch.status == "confirmed")
        .order_by(PlannedWorkout.day, WorkoutActivityMatch.id)
    )
    if from_day:
        q = q.where(PlannedWorkout.day >= from_day)
    if to_day:
        q = q.where(PlannedWorkout.day <= to_day)
    return [_match_dict(m, w, a) for m, w, a in session.execute(q)]


@router.post("", status_code=201)
def confirm_match(body: MatchIn, session: Session = Depends(get_session)):
    workout = session.get(PlannedWorkout, body.planned_workout_id)
    activity = session.get(Activity, body.activity_id)
    if workout is None:
        raise HTTPException(404, "Séance planifiée introuvable")
    if activity is None:
        raise HTTPException(404, "Activité introuvable")
    if workout.status != "planned":
        raise HTTPException(409, "Impossible d'associer une séance annulée")
    if workout.sport != activity.sport or _local_day(activity.start_time) != workout.day:
        raise HTTPException(422, "Le sport et le jour local doivent correspondre")

    existing = session.scalar(select(WorkoutActivityMatch).where(
        WorkoutActivityMatch.status == "confirmed",
        (
            (WorkoutActivityMatch.planned_workout_id == workout.id)
            | (WorkoutActivityMatch.activity_id == activity.id)
        ),
    ))
    if existing:
        raise HTTPException(409, "Cette séance ou cette activité possède déjà une association confirmée")

    # Une association rejetée pour la même paire peut être réactivée.
    rejected = session.scalar(select(WorkoutActivityMatch).where(
        WorkoutActivityMatch.planned_workout_id == workout.id,
        WorkoutActivityMatch.activity_id == activity.id,
        WorkoutActivityMatch.status == "rejected",
    ))
    if rejected:
        rejected.status = "confirmed"
        rejected.method = body.method
        rejected.confidence = body.confidence
        rejected.updated_at = datetime.now(UTC)
        match = rejected
    else:
        match = WorkoutActivityMatch(
            planned_workout_id=workout.id,
            activity_id=activity.id,
            method=body.method,
            confidence=body.confidence,
            status="confirmed",
        )
        session.add(match)

    session.commit()
    session.refresh(match)
    return _match_dict(match, workout, activity)


@router.post("/reject", status_code=201)
def reject_suggestion(body: RejectIn, session: Session = Depends(get_session)):
    workout = session.get(PlannedWorkout, body.planned_workout_id)
    activity = session.get(Activity, body.activity_id)

    if workout is None or activity is None:
        raise HTTPException(404, "Séance planifiée ou activité introuvable")

    if workout.status != "planned":
        raise HTTPException(409, "Impossible de rejeter une association pour une séance annulée")

    if workout.sport != activity.sport or _local_day(activity.start_time) != workout.day:
        raise HTTPException(422, "Le sport et le jour local doivent correspondre")

    existing = session.scalar(
        select(WorkoutActivityMatch).where(
            WorkoutActivityMatch.planned_workout_id == workout.id,
            WorkoutActivityMatch.activity_id == activity.id,
        )
    )

    if existing:
        if existing.status == "confirmed":
            raise HTTPException(
                409,
                "Cette association est déjà confirmée. Supprime-la avant de la rejeter.",
            )

        # Le rejet est déjà enregistré : on actualise simplement sa date.
        existing.status = "rejected"
        existing.updated_at = datetime.now(UTC)
    else:
        session.add(
            WorkoutActivityMatch(
                planned_workout_id=workout.id,
                activity_id=activity.id,
                method="automatic",
                status="rejected",
            )
        )

    session.commit()
    return {"status": "rejected"}


@router.delete("/{match_id}", status_code=204)
def delete_match(match_id: int, session: Session = Depends(get_session)):
    match = session.get(WorkoutActivityMatch, match_id)
    if match is None:
        raise HTTPException(404, "Association introuvable")
    session.delete(match)
    session.commit()
