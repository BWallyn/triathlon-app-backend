
from datetime import date, datetime, time, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import Activity, PlannedWorkout, WorkoutActivityMatch


@pytest.fixture(autouse=True)
def clean_workout_match_data(client):
    with Session(get_engine()) as session:
        session.execute(delete(WorkoutActivityMatch))
        session.execute(delete(Activity))
        session.execute(delete(PlannedWorkout))
        session.commit()

    yield

    with Session(get_engine()) as session:
        session.execute(delete(WorkoutActivityMatch))
        session.execute(delete(Activity))
        session.execute(delete(PlannedWorkout))
        session.commit()


def _new_day() -> date:
    """Date future distincte pour éviter les interférences entre tests."""
    return date(2030, 1, 1) + timedelta(days=int(uuid4().int % 7000))


def _create_workout(client, day, sport="bike", title="Séance test", **extra):
    response = client.post(
        "/plan/workouts",
        json={
            "day": day.isoformat(),
            "sport": sport,
            "title": title,
            **extra,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_activity(day, sport="bike", duration_s=3600, hour=10):
    """Crée une activité directement en base. start_time est stocké en UTC naïf."""
    activity = Activity(
        file_hash=uuid4().hex,
        start_time=datetime.combine(day, time(hour, 0)),
        sport=sport,
        indoor=False,
        duration_s=duration_s,
        distance_m=30000,
    )

    with Session(get_engine()) as session:
        session.add(activity)
        session.commit()
        session.refresh(activity)
        return activity.id


def _confirm(client, workout_id, activity_id, method="manual"):
    return client.post(
        "/plan/matches",
        json={
            "planned_workout_id": workout_id,
            "activity_id": activity_id,
            "method": method,
            "confidence": 0.9,
        },
    )


def test_suggestions_match_same_local_day_and_sport(client):
    day = _new_day()
    workout = _create_workout(client, day, sport="bike")
    activity_id = _create_activity(day, sport="bike")

    # Activité du mauvais sport : elle ne doit pas être proposée.
    wrong_sport_id = _create_activity(day, sport="run")

    response = client.get(
        "/plan/matches/suggestions",
        params={"from_day": day.isoformat(), "to_day": day.isoformat()},
    )

    assert response.status_code == 200
    pairs = {
        (item["planned_workout_id"], item["activity_id"])
        for item in response.json()
    }

    assert (workout["id"], activity_id) in pairs
    assert (workout["id"], wrong_sport_id) not in pairs


def test_suggestions_use_paris_local_day(client):
    day = _new_day()
    workout = _create_workout(client, day, sport="bike")

    # 23h30 UTC correspond à 00h30 le lendemain à Paris en hiver.
    activity = Activity(
        file_hash=uuid4().hex,
        start_time=datetime.combine(day - timedelta(days=1), time(23, 30)),
        sport="bike",
        indoor=False,
        duration_s=3600,
    )
    with Session(get_engine()) as session:
        session.add(activity)
        session.commit()
        session.refresh(activity)
        activity_id = activity.id

    response = client.get(
        "/plan/matches/suggestions",
        params={"from_day": day.isoformat(), "to_day": day.isoformat()},
    )

    assert response.status_code == 200
    assert any(
        item["planned_workout_id"] == workout["id"]
        and item["activity_id"] == activity_id
        for item in response.json()
    )


def test_confirm_match_and_list_matches(client):
    day = _new_day()
    workout = _create_workout(client, day)
    activity_id = _create_activity(day)

    response = _confirm(client, workout["id"], activity_id)

    assert response.status_code == 201
    assert response.json()["status"] == "confirmed"
    assert response.json()["method"] == "manual"

    matches = client.get(
        "/plan/matches",
        params={"from_day": day.isoformat(), "to_day": day.isoformat()},
    )

    assert matches.status_code == 200
    assert len(matches.json()) == 1
    assert matches.json()[0]["planned_workout_id"] == workout["id"]
    assert matches.json()[0]["activity_id"] == activity_id


def test_confirmed_match_disappears_from_suggestions(client):
    day = _new_day()
    workout = _create_workout(client, day)
    activity_id = _create_activity(day)

    assert _confirm(client, workout["id"], activity_id).status_code == 201

    response = client.get(
        "/plan/matches/suggestions",
        params={"from_day": day.isoformat(), "to_day": day.isoformat()},
    )

    assert response.status_code == 200
    assert not any(
        item["planned_workout_id"] == workout["id"]
        for item in response.json()
    )


def test_confirm_rejects_wrong_sport(client):
    day = _new_day()
    workout = _create_workout(client, day, sport="bike")
    activity_id = _create_activity(day, sport="run")

    response = _confirm(client, workout["id"], activity_id)

    assert response.status_code == 422


def test_confirm_rejects_wrong_day(client):
    day = _new_day()
    workout = _create_workout(client, day, sport="bike")
    activity_id = _create_activity(day + timedelta(days=1), sport="bike")

    response = _confirm(client, workout["id"], activity_id)

    assert response.status_code == 422


def test_one_workout_cannot_have_two_confirmed_activities(client):
    day = _new_day()
    workout = _create_workout(client, day)
    activity_a = _create_activity(day)
    activity_b = _create_activity(day, duration_s=4200)

    assert _confirm(client, workout["id"], activity_a).status_code == 201

    response = _confirm(client, workout["id"], activity_b)
    assert response.status_code == 409


def test_one_activity_cannot_be_assigned_to_two_workouts(client):
    day = _new_day()
    workout_a = _create_workout(client, day, title="Séance A")
    workout_b = _create_workout(client, day, title="Séance B")
    activity_id = _create_activity(day)

    assert _confirm(client, workout_a["id"], activity_id).status_code == 201

    response = _confirm(client, workout_b["id"], activity_id)
    assert response.status_code == 409


def test_rejected_pair_is_not_suggested_and_can_be_reconfirmed(client):
    day = _new_day()
    workout = _create_workout(client, day)
    activity_id = _create_activity(day)

    rejected = client.post(
        "/plan/matches/reject",
        json={
            "planned_workout_id": workout["id"],
            "activity_id": activity_id,
        },
    )
    assert rejected.status_code == 201

    suggestions = client.get(
        "/plan/matches/suggestions",
        params={"from_day": day.isoformat(), "to_day": day.isoformat()},
    )
    assert not any(
        item["planned_workout_id"] == workout["id"]
        and item["activity_id"] == activity_id
        for item in suggestions.json()
    )

    # L'utilisateur peut revenir sur son rejet et confirmer la paire.
    confirmed = _confirm(client, workout["id"], activity_id)
    assert confirmed.status_code == 201
    assert confirmed.json()["status"] == "confirmed"


def test_reject_cannot_overwrite_confirmed_match(client):
    day = _new_day()
    workout = _create_workout(client, day)
    activity_id = _create_activity(day)

    assert _confirm(client, workout["id"], activity_id).status_code == 201

    response = client.post(
        "/plan/matches/reject",
        json={
            "planned_workout_id": workout["id"],
            "activity_id": activity_id,
        },
    )

    assert response.status_code == 409

    matches = client.get(
        "/plan/matches",
        params={"from_day": day.isoformat(), "to_day": day.isoformat()},
    ).json()

    assert len(matches) == 1
    assert matches[0]["status"] == "confirmed"


def test_delete_match_makes_pair_available_again(client):
    day = _new_day()
    workout = _create_workout(client, day)
    activity_id = _create_activity(day)

    created = _confirm(client, workout["id"], activity_id)
    assert created.status_code == 201
    match_id = created.json()["id"]

    deleted = client.delete(f"/plan/matches/{match_id}")
    assert deleted.status_code == 204

    missing = client.delete(f"/plan/matches/{match_id}")
    assert missing.status_code == 404

    suggestions = client.get(
        "/plan/matches/suggestions",
        params={"from_day": day.isoformat(), "to_day": day.isoformat()},
    )

    assert any(
        item["planned_workout_id"] == workout["id"]
        and item["activity_id"] == activity_id
        for item in suggestions.json()
    )


def test_cannot_confirm_cancelled_workout(client):
    day = _new_day()
    workout = _create_workout(client, day)
    activity_id = _create_activity(day)

    cancelled = client.put(
        f"/plan/workouts/{workout['id']}",
        json={
            "day": day.isoformat(),
            "sport": "bike",
            "title": "Séance annulée",
            "status": "cancelled",
        },
    )
    assert cancelled.status_code == 200

    response = _confirm(client, workout["id"], activity_id)
    assert response.status_code == 409


def test_audit_reports_unmatched_activity_and_past_workout(client):
    day = date.today() - timedelta(days=3)

    workout = _create_workout(
        client,
        day,
        sport="bike",
        title="Vélo endurance",
        target_duration_min=60,
    )
    activity_id = _create_activity(day, sport="bike", duration_s=3600)

    response = client.get(
        "/plan/matches/audit",
        params={
            "from_day": day.isoformat(),
            "to_day": day.isoformat(),
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert data["summary"]["unmatched_activities"] == 1
    assert data["summary"]["past_workouts_without_activity"] == 1
    assert data["summary"]["cancelled_workouts"] == 0

    assert data["unmatched_activities"][0]["id"] == activity_id
    assert data["past_workouts_without_activity"][0]["id"] == workout["id"]


def test_audit_does_not_report_confirmed_match_as_unmatched(client):
    day = date.today() - timedelta(days=3)
    workout = _create_workout(client, day)
    activity_id = _create_activity(day)

    assert _confirm(client, workout["id"], activity_id).status_code == 201

    response = client.get(
        "/plan/matches/audit",
        params={
            "from_day": day.isoformat(),
            "to_day": day.isoformat(),
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert data["summary"]["unmatched_activities"] == 0
    assert data["summary"]["past_workouts_without_activity"] == 0


def test_audit_excludes_future_workouts_from_past_workout_alerts(client):
    day = date.today() + timedelta(days=3)
    workout = _create_workout(client, day)

    response = client.get(
        "/plan/matches/audit",
        params={
            "from_day": day.isoformat(),
            "to_day": day.isoformat(),
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert data["summary"]["past_workouts_without_activity"] == 0
    assert data["summary"]["unmatched_activities"] == 0
    assert workout["id"] not in [
        item["id"] for item in data["past_workouts_without_activity"]
    ]


def test_comparison_returns_duration_and_distance_deltas(client):
    day = _new_day()
    workout = _create_workout(
        client,
        day,
        sport="bike",
        target_duration_min=60,
        target_distance_m=30000,
    )
    activity_id = _create_activity(
        day,
        sport="bike",
        duration_s=3900,
    )

    assert _confirm(client, workout["id"], activity_id).status_code == 201

    response = client.get(
        "/plan/matches/comparison",
        params={
            "from_day": day.isoformat(),
            "to_day": day.isoformat(),
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert len(data) == 1
    comparison = data[0]["comparison"]

    assert comparison["duration"]["target_s"] == 3600
    assert comparison["duration"]["actual_s"] == 3900
    assert comparison["duration"]["delta_s"] == 300
    assert comparison["duration"]["delta_pct"] == 8.3

    assert comparison["distance"]["target_m"] == 30000
    assert comparison["distance"]["actual_m"] == 30000
    assert comparison["distance"]["delta_m"] == 0
    assert comparison["distance"]["delta_pct"] == 0

    assert comparison["sport_matches"] is True
    assert comparison["day_matches"] is True


def test_comparison_keeps_missing_targets_as_none(client):
    day = _new_day()
    workout = _create_workout(client, day)
    activity_id = _create_activity(day)

    assert _confirm(client, workout["id"], activity_id).status_code == 201

    response = client.get(
        "/plan/matches/comparison",
        params={
            "from_day": day.isoformat(),
            "to_day": day.isoformat(),
        },
    )

    assert response.status_code == 200
    comparison = response.json()[0]["comparison"]

    assert comparison["duration"]["target_s"] is None
    assert comparison["duration"]["delta_s"] is None
    assert comparison["duration"]["delta_pct"] is None

    assert comparison["distance"]["target_m"] is None
    assert comparison["distance"]["delta_m"] is None
    assert comparison["distance"]["delta_pct"] is None


def test_audit_rejects_invalid_date_range(client):
    today = date.today()

    response = client.get(
        "/plan/matches/audit",
        params={
            "from_day": (today + timedelta(days=1)).isoformat(),
            "to_day": today.isoformat(),
        },
    )

    assert response.status_code == 422
