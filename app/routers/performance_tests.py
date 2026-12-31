
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import PerformanceTest

router = APIRouter(prefix="/performance-tests", tags=["performance-tests"])


class PerformanceTestCreate(BaseModel):
    test_type: Literal["run_vma", "run_lthr", "bike_ftp", "swim_css"]
    protocol: Literal["6_min", "30_min", "20_min", "400_200"]
    test_date: date
    source: Literal["coach", "club", "personal"]
    raw_results: dict[str, float]
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_protocol_and_results(self):
        expected = {
            "run_vma": ("run", "6_min", {"distance_m"}),
            "run_lthr": ("run", "30_min", {"avg_hr_last_20"}),
            "bike_ftp": ("bike", "20_min", {"avg_power_20min"}),
            "swim_css": ("swim", "400_200", {"time_400_s", "time_200_s"}),
        }

        _sport, protocol, required_fields = expected[self.test_type]

        if self.protocol != protocol:
            raise ValueError(
                f"{self.test_type} requires the {protocol} protocol"
            )

        if set(self.raw_results) != required_fields:
            raise ValueError(
                f"raw_results must contain exactly: {sorted(required_fields)}"
            )

        if any(value <= 0 for value in self.raw_results.values()):
            raise ValueError("All raw result values must be positive")

        if self.test_type == "run_lthr":
            value = self.raw_results["avg_hr_last_20"]
            if not 80 <= value <= 240:
                raise ValueError("Threshold heart rate must be between 80 and 240 bpm")

        if self.test_type == "swim_css":
            t400 = self.raw_results["time_400_s"]
            t200 = self.raw_results["time_200_s"]
            if t400 <= t200 * 2:
                raise ValueError("The 400 m time must be greater than twice the 200 m time")

        return self


def calculate_reference(test: PerformanceTestCreate) -> tuple[str, float, str]:
    values = test.raw_results

    if test.test_type == "run_vma":
        return "run", values["distance_m"] * 0.01, "km/h"

    if test.test_type == "run_lthr":
        return "run", values["avg_hr_last_20"], "bpm"

    if test.test_type == "bike_ftp":
        return "bike", values["avg_power_20min"] * 0.95, "W"

    t400 = values["time_400_s"]
    t200 = values["time_200_s"]
    return "swim", (t400 - t200) / 2, "s/100m"


def test_to_dict(test: PerformanceTest) -> dict:
    return {
        "id": test.id,
        "sport": test.sport,
        "test_type": test.test_type,
        "protocol": test.protocol,
        "test_date": test.test_date.isoformat(),
        "source": test.source,
        "raw_results": test.raw_results,
        "reference_value": test.reference_value,
        "reference_unit": test.reference_unit,
        "notes": test.notes,
        "is_validated": test.is_validated,
        "validated_at": (
            test.validated_at.isoformat() if test.validated_at else None
        ),
        "created_at": test.created_at.isoformat() if test.created_at else None,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_performance_test(
    body: PerformanceTestCreate,
    session: Session = Depends(get_session),
):
    sport, reference_value, reference_unit = calculate_reference(body)

    test = PerformanceTest(
        sport=sport,
        test_type=body.test_type,
        protocol=body.protocol,
        test_date=body.test_date,
        source=body.source,
        raw_results=body.raw_results,
        reference_value=reference_value,
        reference_unit=reference_unit,
        notes=body.notes,
        is_validated=False,
    )

    session.add(test)
    session.commit()
    session.refresh(test)
    return test_to_dict(test)


@router.get("")
def list_performance_tests(
    sport: str | None = None,
    test_type: str | None = None,
    session: Session = Depends(get_session),
):
    query = select(PerformanceTest).order_by(
        PerformanceTest.test_date.desc(),
        PerformanceTest.id.desc(),
    )

    if sport is not None:
        if sport not in {"run", "bike", "swim"}:
            raise HTTPException(status_code=422, detail="Invalid sport")
        query = query.where(PerformanceTest.sport == sport)

    if test_type is not None:
        if test_type not in {"run_vma", "run_lthr", "bike_ftp", "swim_css"}:
            raise HTTPException(status_code=422, detail="Invalid test_type")
        query = query.where(PerformanceTest.test_type == test_type)

    return [test_to_dict(test) for test in session.scalars(query).all()]


@router.get("/{test_id}")
def get_performance_test(
    test_id: int,
    session: Session = Depends(get_session),
):
    test = session.get(PerformanceTest, test_id)
    if test is None:
        raise HTTPException(status_code=404, detail="Performance test not found")
    return test_to_dict(test)


@router.post("/{test_id}/validate")
def validate_performance_test(
    test_id: int,
    session: Session = Depends(get_session),
):
    test = session.get(PerformanceTest, test_id)
    if test is None:
        raise HTTPException(status_code=404, detail="Performance test not found")

    if not test.is_validated:
        test.is_validated = True
        test.validated_at = datetime.now(UTC)
        session.commit()
        session.refresh(test)

    return test_to_dict(test)
