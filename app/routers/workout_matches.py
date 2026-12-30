"""Rapprochement et contrôle des séances planifiées et activités réalisées."""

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
    """Convertit un timestamp UTC (naïf ou timezone-aware) en date locale."""
    aware = value.replace(tzinfo=UTC) if value.tzinfo is None else value
    return aware.astimezone(LOCAL_TZ).date()


def _activity_dict(activity: Activity) -> dict:
    return {
        "id": activity.id,
        "start_time": activity.start_time.isoformat() + "Z",
        "day": _local_day(activity.start_time).isoformat(),
        "sport": activity.sport,
        "duration_s": activity.duration_s,
        "distance_m": activity.distance_m,
        "indoor": activity.indoor,
    }


def _workout_dict(workout: PlannedWorkout) -> dict:
    return {
        "id": workout.id,
        "day": workout.day.isoformat(),
        "sport": workout.sport,
        "title": workout.title,
        "status": workout.status,
        "target_duration_min": workout.target_duration_min,
        "target_distance_m": workout.target_distance_m,
        "intensity": workout.intensity,
        "priority": workout.priority,
        "source": workout.source,
    }


def _match_dict(
    match: WorkoutActivityMatch,
    workout: PlannedWorkout,
    activity: Activity,
) -> dict:
    return {
        "id": match.id,
        "planned_workout_id": match.planned_workout_id,
        "activity_id": match.activity_id,
        "method": match.method,
        "confidence": match.confidence,
        "status": match.status,
        "created_at": match.created_at.isoformat() + "Z",
        "planned_workout": _workout_dict(workout),
        "activity": _activity_dict(activity),
    }


def _comparison_dict(
    match: WorkoutActivityMatch,
    workout: PlannedWorkout,
    activity: Activity,
) -> dict:
    """Construit une comparaison sans inventer de cible manquante."""
    target_duration_s = (
        workout.target_duration_min * 60
        if workout.target_duration_min is not None
        else None
    )
    actual_duration_s = activity.duration_s

    duration_delta_s = (
        actual_duration_s - target_duration_s
        if target_duration_s is not None
        else None
    )
    duration_delta_pct = (
        duration_delta_s / target_duration_s * 100
        if target_duration_s not in (None, 0)
        else None
    )

    target_distance_m = workout.target_distance_m
    actual_distance_m = activity.distance_m

    distance_delta_m = (
        actual_distance_m - target_distance_m
        if target_distance_m is not None and actual_distance_m is not None
        else None
    )
    distance_delta_pct = (
        distance_delta_m / target_distance_m * 100
        if target_distance_m not in (None, 0) and distance_delta_m is not None
        else None
    )

    return {
        "match_id": match.id,
        "method": match.method,
        "confidence": match.confidence,
        "planned_workout": _workout_dict(workout),
        "activity": _activity_dict(activity),
        "comparison": {
            "duration": {
                "target_s": target_duration_s,
                "actual_s": actual_duration_s,
                "delta_s": duration_delta_s,
                "delta_pct": (
                    round(duration_delta_pct, 1)
                    if duration_delta_pct is not None
                    else None
                ),
            },
            "distance": {
                "target_m": target_distance_m,
                "actual_m": actual_distance_m,
                "delta_m": distance_delta_m,
                "delta_pct": (
                    round(distance_delta_pct, 1)
                    if distance_delta_pct is not None
                    else None
                ),
            },
            "sport_matches": workout.sport == activity.sport,
            "day_matches": _local_day(activity.start_time) == workout.day,
            "intensity": workout.intensity,
        },
    }


def _suggestion(workout: PlannedWorkout, activity: Activity) -> dict:
    duration_target = (
        workout.target_duration_min * 60
        if workout.target_duration_min is not None
        else None
    )
    duration_delta_pct = (
        abs(activity.duration_s - duration_target) / duration_target
        if duration_target not in (None, 0)
        else None
    )

    # La date et le sport sont des critères obligatoires.
    # La durée sert uniquement au classement de la suggestion.
    confidence = 0.85 if duration_delta_pct is None else max(
        0.50, 0.95 - min(duration_delta_pct, 1.0) * 0.35
    )

    return {
        "planned_workout_id": workout.id,
        "activity_id": activity.id,
        "confidence": round(confidence, 2),
        "planned_workout": _workout_dict(workout),
        "activity": _activity_dict(activity),
    }


class MatchIn(BaseModel):
    planned_workout_id: int = Field(gt=0)
    activity_id: int = Field(gt=0)
    method: str = Field(default="manual", pattern="^(manual|automatic)$")
    confidence: float | None = Field(default=None, ge=0, le=1)


class RejectIn(BaseModel):
    planned_workout_id: int = Field(gt=0)
    activity_id: int = Field(gt=0)


def _validate_date_range(from_day: date, to_day: date) -> None:
    if to_day < from_day:
        raise HTTPException(
            422,
            "to_day doit être postérieur ou égal à from_day",
        )


@router.get("/suggestions")
def list_suggestions(
    from_day: date,
    to_day: date,
    session: Session = Depends(get_session),
):
    _validate_date_range(from_day, to_day)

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

    confirmed_workouts = {
        m.planned_workout_id for m in matches if m.status == "confirmed"
    }
    confirmed_activities = {
        m.activity_id for m in matches if m.status == "confirmed"
    }
    rejected_pairs = {
        (m.planned_workout_id, m.activity_id)
        for m in matches
        if m.status == "rejected"
    }

    result = []
    for workout in workouts:
        if workout.id in confirmed_workouts:
            continue

        candidates = [
            activity
            for activity in activities
            if activity.id not in confirmed_activities
            and activity.sport == workout.sport
            and _local_day(activity.start_time) == workout.day
            and (workout.id, activity.id) not in rejected_pairs
        ]
        candidates.sort(key=lambda activity: (
            abs(
                activity.duration_s - workout.target_duration_min * 60
            )
            if workout.target_duration_min is not None
            else 0,
            activity.id,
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
    if from_day and to_day:
        _validate_date_range(from_day, to_day)

    query = (
        select(WorkoutActivityMatch, PlannedWorkout, Activity)
        .join(
            PlannedWorkout,
            PlannedWorkout.id == WorkoutActivityMatch.planned_workout_id,
        )
        .join(
            Activity,
            Activity.id == WorkoutActivityMatch.activity_id,
        )
        .where(WorkoutActivityMatch.status == "confirmed")
        .order_by(PlannedWorkout.day, WorkoutActivityMatch.id)
    )
    if from_day:
        query = query.where(PlannedWorkout.day >= from_day)
    if to_day:
        query = query.where(PlannedWorkout.day <= to_day)

    return [
        _match_dict(match, workout, activity)
        for match, workout, activity in session.execute(query)
    ]


@router.get("/comparison")
def list_comparisons(
    from_day: date,
    to_day: date,
    session: Session = Depends(get_session),
):
    """Retourne les écarts prévu/réalisé pour les associations confirmées."""
    _validate_date_range(from_day, to_day)

    query = (
        select(WorkoutActivityMatch, PlannedWorkout, Activity)
        .join(
            PlannedWorkout,
            PlannedWorkout.id == WorkoutActivityMatch.planned_workout_id,
        )
        .join(
            Activity,
            Activity.id == WorkoutActivityMatch.activity_id,
        )
        .where(
            WorkoutActivityMatch.status == "confirmed",
            PlannedWorkout.day >= from_day,
            PlannedWorkout.day <= to_day,
        )
        .order_by(PlannedWorkout.day, WorkoutActivityMatch.id)
    )

    return [
        _comparison_dict(match, workout, activity)
        for match, workout, activity in session.execute(query)
    ]


@router.get("/audit")
def audit_workouts(
    from_day: date,
    to_day: date,
    session: Session = Depends(get_session),
):
    """
    Signale les éléments qui nécessitent une vérification manuelle.

    Une séance passée sans association n'est pas déclarée manquée :
    elle est simplement signalée comme sans réalisation associée.
    """
    _validate_date_range(from_day, to_day)
    today = datetime.now(LOCAL_TZ).date()

    workouts = list(session.scalars(
        select(PlannedWorkout)
        .where(
            PlannedWorkout.day >= from_day,
            PlannedWorkout.day <= to_day,
        )
        .order_by(PlannedWorkout.day, PlannedWorkout.id)
    ))
    activities = list(session.scalars(
        select(Activity).order_by(Activity.start_time)
    ))
    matches = list(session.scalars(select(WorkoutActivityMatch)))

    confirmed_workout_ids = {
        match.planned_workout_id
        for match in matches
        if match.status == "confirmed"
    }
    confirmed_activity_ids = {
        match.activity_id
        for match in matches
        if match.status == "confirmed"
    }

    unmatched_activities = [
        activity
        for activity in activities
        if activity.id not in confirmed_activity_ids
        and from_day <= _local_day(activity.start_time) <= to_day
    ]

    workouts_without_activity = [
        workout
        for workout in workouts
        if workout.status == "planned"
        and workout.day < today
        and workout.id not in confirmed_workout_ids
    ]

    cancelled_workouts = [
        workout
        for workout in workouts
        if workout.status == "cancelled"
    ]

    return {
        "period": {
            "from_day": from_day.isoformat(),
            "to_day": to_day.isoformat(),
        },
        "summary": {
            "unmatched_activities": len(unmatched_activities),
            "past_workouts_without_activity": len(workouts_without_activity),
            "cancelled_workouts": len(cancelled_workouts),
        },
        "unmatched_activities": [
            _activity_dict(activity)
            for activity in unmatched_activities
        ],
        "past_workouts_without_activity": [
            _workout_dict(workout)
            for workout in workouts_without_activity
        ],
        "cancelled_workouts": [
            _workout_dict(workout)
            for workout in cancelled_workouts
        ],
    }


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
    if (
        workout.sport != activity.sport
        or _local_day(activity.start_time) != workout.day
    ):
        raise HTTPException(
            422,
            "Le sport et le jour local doivent correspondre",
        )

    existing = session.scalar(select(WorkoutActivityMatch).where(
        WorkoutActivityMatch.status == "confirmed",
        (
            (WorkoutActivityMatch.planned_workout_id == workout.id)
            | (WorkoutActivityMatch.activity_id == activity.id)
        ),
    ))
    if existing:
        raise HTTPException(
            409,
            "Cette séance ou cette activité possède déjà une association confirmée",
        )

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
        raise HTTPException(
            404,
            "Séance planifiée ou activité introuvable",
        )

    if workout.status != "planned":
        raise HTTPException(
            409,
            "Impossible de rejeter une association pour une séance annulée",
        )

    if (
        workout.sport != activity.sport
        or _local_day(activity.start_time) != workout.day
    ):
        raise HTTPException(
            422,
            "Le sport et le jour local doivent correspondre",
        )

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
