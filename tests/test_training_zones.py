
from datetime import date

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import PerformanceTest, TrainingZone, TrainingZoneSet


@pytest.fixture(autouse=True)
def clean_training_zones(client):
    with Session(get_engine()) as session:
        session.execute(delete(TrainingZone))
        session.execute(delete(TrainingZoneSet))
        session.execute(delete(PerformanceTest))
        session.commit()

    yield

    with Session(get_engine()) as session:
        session.execute(delete(TrainingZone))
        session.execute(delete(TrainingZoneSet))
        session.execute(delete(PerformanceTest))
        session.commit()


def create_validated_test(client, test_type="run_vma"):
    payloads = {
        "run_vma": {
            "protocol": "6_min",
            "raw_results": {"distance_m": 2000},
        },
        "run_lthr": {
            "protocol": "30_min",
            "raw_results": {"avg_hr_last_20": 167},
        },
        "bike_ftp": {
            "protocol": "20_min",
            "raw_results": {"avg_power_20min": 250},
        },
        "swim_css": {
            "protocol": "400_200",
            "raw_results": {"time_400_s": 360, "time_200_s": 170},
        },
    }

    payload = {
        "test_type": test_type,
        "test_date": date(2026, 12, 30).isoformat(),
        "source": "personal",
        **payloads[test_type],
    }
    response = client.post("/performance-tests", json=payload)
    assert response.status_code == 201

    test_id = response.json()["id"]
    validation = client.post(f"/performance-tests/{test_id}/validate")
    assert validation.status_code == 200

    return test_id


def create_zone_set(client, test_type="run_vma"):
    test_id = create_validated_test(client, test_type)
    response = client.post("/training-zones/sets", params={"test_id": test_id})
    assert response.status_code == 201
    return response.json()


def test_zone_set_requires_validated_test(client):
    response = client.post(
        "/performance-tests",
        json={
            "test_type": "run_vma",
            "protocol": "6_min",
            "test_date": "2026-12-30",
            "source": "personal",
            "raw_results": {"distance_m": 2000},
        },
    )
    test_id = response.json()["id"]

    result = client.post("/training-zones/sets", params={"test_id": test_id})

    assert result.status_code == 409


def test_create_run_vma_zone_set(client):
    zone_set = create_zone_set(client)

    assert zone_set["test_type"] == "run_vma"
    assert zone_set["reference_value"] == 20
    assert zone_set["reference_unit"] == "km/h"
    assert zone_set["is_active"] is False
    assert len(zone_set["zones"]) == 6

    assert zone_set["zones"][0]["code"] == "Z1"
    assert zone_set["zones"][0]["lower_bound"] == 0
    assert zone_set["zones"][0]["upper_bound"] == 14
    assert zone_set["zones"][-1]["code"] == "Z6"
    assert zone_set["zones"][-1]["lower_bound"] == 20
    assert zone_set["zones"][-1]["upper_bound"] is None


@pytest.mark.parametrize(
    ("test_type", "expected_count", "expected_unit"),
    [
        ("run_lthr", 7, "bpm"),
        ("bike_ftp", 7, "W"),
        ("swim_css", 5, "s/100m"),
    ],
)
def test_create_zone_sets_for_other_sports(
    client, test_type, expected_count, expected_unit
):
    zone_set = create_zone_set(client, test_type)

    assert len(zone_set["zones"]) == expected_count
    assert zone_set["reference_unit"] == expected_unit
    assert all(zone["origin"] == "calculated" for zone in zone_set["zones"])


def test_duplicate_zone_set_is_rejected(client):
    first = create_zone_set(client)
    response = client.post(
        "/training-zones/sets",
        params={"test_id": first["test_id"]},
    )

    assert response.status_code == 409


def test_zone_set_activation(client):
    zone_set = create_zone_set(client)

    response = client.post(
        f"/training-zones/sets/{zone_set['id']}/activate"
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is True
    assert response.json()["activated_at"] is not None


def test_activation_replaces_only_same_test_type(client):
    first = create_zone_set(client, "run_vma")
    second = create_zone_set(client, "run_vma")
    bike = create_zone_set(client, "bike_ftp")

    client.post(f"/training-zones/sets/{first['id']}/activate")
    client.post(f"/training-zones/sets/{bike['id']}/activate")
    client.post(f"/training-zones/sets/{second['id']}/activate")

    active = client.get("/training-zones/active").json()
    active_by_type = {item["test_type"]: item["id"] for item in active}

    assert active_by_type == {
        "run_vma": second["id"],
        "bike_ftp": bike["id"],
    }


def test_manual_zone_override_preserves_calculated_values(client):
    zone_set = create_zone_set(client)
    client.post(f"/training-zones/sets/{zone_set['id']}/activate")

    response = client.patch(
        f"/training-zones/sets/{zone_set['id']}/zones/Z2",
        json={
            "lower_bound": 15,
            "upper_bound": 16.5,
            "reason": "Coach adjustment after field assessment",
        },
    )

    assert response.status_code == 200
    zone = response.json()

    assert zone["origin"] == "manual"
    assert zone["lower_bound"] == 15
    assert zone["upper_bound"] == 16.5
    assert zone["calculated_lower_bound"] == 14
    assert zone["calculated_upper_bound"] == 16
    assert zone["override_reason"] == "Coach adjustment after field assessment"


def test_inactive_zone_set_cannot_be_overridden(client):
    zone_set = create_zone_set(client)

    response = client.patch(
        f"/training-zones/sets/{zone_set['id']}/zones/Z2",
        json={
            "lower_bound": 15,
            "upper_bound": 16,
            "reason": "Coach adjustment",
        },
    )

    assert response.status_code == 409


def test_list_zone_sets_and_active_sets(client):
    zone_set = create_zone_set(client)
    client.post(f"/training-zones/sets/{zone_set['id']}/activate")

    history = client.get("/training-zones/sets")
    active = client.get("/training-zones/active")

    assert history.status_code == 200
    assert len(history.json()) == 1
    assert active.status_code == 200
    assert len(active.json()) == 1
    assert active.json()[0]["id"] == zone_set["id"]


def test_unknown_test_returns_404(client):
    response = client.post(
        "/training-zones/sets",
        params={"test_id": 999999},
    )
    assert response.status_code == 404
