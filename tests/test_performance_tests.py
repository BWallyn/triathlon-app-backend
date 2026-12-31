from datetime import date

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import PerformanceTest


@pytest.fixture(autouse=True)
def clean_performance_tests(client):
    with Session(get_engine()) as session:
        session.execute(delete(PerformanceTest))
        session.commit()

    yield

    with Session(get_engine()) as session:
        session.execute(delete(PerformanceTest))
        session.commit()


def test_create_run_vma_test(client):
    response = client.post(
        "/performance-tests",
        json={
            "test_type": "run_vma",
            "protocol": "6_min",
            "test_date": "2026-12-30",
            "source": "club",
            "raw_results": {"distance_m": 2000},
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["sport"] == "run"
    assert data["reference_value"] == 20
    assert data["reference_unit"] == "km/h"
    assert data["is_validated"] is False


def test_create_run_lthr_test(client):
    response = client.post(
        "/performance-tests",
        json={
            "test_type": "run_lthr",
            "protocol": "30_min",
            "test_date": "2026-12-30",
            "source": "coach",
            "raw_results": {"avg_hr_last_20": 167},
        },
    )

    assert response.status_code == 201
    assert response.json()["reference_value"] == 167
    assert response.json()["reference_unit"] == "bpm"


def test_create_bike_ftp_test(client):
    response = client.post(
        "/performance-tests",
        json={
            "test_type": "bike_ftp",
            "protocol": "20_min",
            "test_date": "2026-12-30",
            "source": "personal",
            "raw_results": {"avg_power_20min": 250},
        },
    )

    assert response.status_code == 201
    assert response.json()["reference_value"] == 237.5
    assert response.json()["reference_unit"] == "W"


def test_create_swim_css_test(client):
    response = client.post(
        "/performance-tests",
        json={
            "test_type": "swim_css",
            "protocol": "400_200",
            "test_date": "2026-12-30",
            "source": "club",
            "raw_results": {
                "time_400_s": 360,
                "time_200_s": 170,
            },
        },
    )

    assert response.status_code == 201
    assert response.json()["reference_value"] == 95
    assert response.json()["reference_unit"] == "s/100m"


def test_test_is_not_validated_automatically(client):
    created = client.post(
        "/performance-tests",
        json={
            "test_type": "run_vma",
            "protocol": "6_min",
            "test_date": "2026-12-30",
            "source": "personal",
            "raw_results": {"distance_m": 2000},
        },
    ).json()

    assert created["is_validated"] is False
    assert created["validated_at"] is None


def test_validate_test(client):
    created = client.post(
        "/performance-tests",
        json={
            "test_type": "run_vma",
            "protocol": "6_min",
            "test_date": "2026-12-30",
            "source": "personal",
            "raw_results": {"distance_m": 2000},
        },
    ).json()

    response = client.post(f"/performance-tests/{created['id']}/validate")

    assert response.status_code == 200
    assert response.json()["is_validated"] is True
    assert response.json()["validated_at"] is not None


def test_validate_test_is_idempotent(client):
    created = client.post(
        "/performance-tests",
        json={
            "test_type": "run_vma",
            "protocol": "6_min",
            "test_date": "2026-12-30",
            "source": "personal",
            "raw_results": {"distance_m": 2000},
        },
    ).json()

    first = client.post(f"/performance-tests/{created['id']}/validate").json()
    second = client.post(f"/performance-tests/{created['id']}/validate").json()

    assert first["validated_at"] == second["validated_at"]


def test_list_tests_and_filter_by_sport(client):
    client.post(
        "/performance-tests",
        json={
            "test_type": "run_vma",
            "protocol": "6_min",
            "test_date": "2026-12-30",
            "source": "personal",
            "raw_results": {"distance_m": 2000},
        },
    )
    client.post(
        "/performance-tests",
        json={
            "test_type": "bike_ftp",
            "protocol": "20_min",
            "test_date": "2026-12-29",
            "source": "personal",
            "raw_results": {"avg_power_20min": 250},
        },
    )

    response = client.get("/performance-tests", params={"sport": "run"})

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["test_type"] == "run_vma"


def test_get_test_by_id(client):
    created = client.post(
        "/performance-tests",
        json={
            "test_type": "run_vma",
            "protocol": "6_min",
            "test_date": "2026-12-30",
            "source": "personal",
            "raw_results": {"distance_m": 2000},
        },
    ).json()

    response = client.get(f"/performance-tests/{created['id']}")

    assert response.status_code == 200
    assert response.json()["id"] == created["id"]


def test_get_unknown_test_returns_404(client):
    response = client.get("/performance-tests/999999")
    assert response.status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {
            "test_type": "run_vma",
            "protocol": "30_min",
            "raw_results": {"distance_m": 2000},
        },
        {
            "test_type": "swim_css",
            "protocol": "400_200",
            "raw_results": {"time_400_s": 300, "time_200_s": 160},
        },
        {
            "test_type": "bike_ftp",
            "protocol": "20_min",
            "raw_results": {"avg_power_20min": -1},
        },
    ],
)
def test_invalid_test_data_is_rejected(client, payload):
    body = {
        "test_date": date(2026, 12, 30).isoformat(),
        "source": "personal",
        **payload,
    }

    response = client.post("/performance-tests", json=body)

    assert response.status_code == 422
