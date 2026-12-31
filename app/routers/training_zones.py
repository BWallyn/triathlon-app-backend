
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import PerformanceTest, TrainingZone, TrainingZoneSet
from app.services.training_zones import (
    CALCULATION_VERSION,
    calculate_zones,
    get_calculation_method,
)

router = APIRouter(prefix="/training-zones", tags=["training-zones"])


class ZoneOverride(BaseModel):
    lower_bound: float | None
    upper_bound: float | None
    reason: str = Field(min_length=3, max_length=1000)

    @model_validator(mode="after")
    def validate_bounds(self):
        if (
            self.lower_bound is not None
            and self.upper_bound is not None
            and self.lower_bound > self.upper_bound
        ):
            raise ValueError("lower_bound must not exceed upper_bound")
        return self


def zone_to_dict(zone: TrainingZone) -> dict:
    return {
        "id": zone.id,
        "code": zone.code,
        "name": zone.name,
        "sort_order": zone.sort_order,
        "lower_bound": zone.lower_bound,
        "upper_bound": zone.upper_bound,
        "unit": zone.unit,
        "calculated_lower_bound": zone.calculated_lower_bound,
        "calculated_upper_bound": zone.calculated_upper_bound,
        "origin": zone.origin,
        "override_reason": zone.override_reason,
    }


def zone_set_to_dict(zone_set: TrainingZoneSet, session: Session) -> dict:
    zones = session.scalars(
        select(TrainingZone)
        .where(TrainingZone.zone_set_id == zone_set.id)
        .order_by(TrainingZone.sort_order)
    ).all()

    return {
        "id": zone_set.id,
        "test_id": zone_set.test_id,
        "test_type": zone_set.test_type,
        "reference_value": zone_set.reference_value,
        "reference_unit": zone_set.reference_unit,
        "calculation_method": zone_set.calculation_method,
        "calculation_version": zone_set.calculation_version,
        "is_active": zone_set.is_active,
        "created_at": zone_set.created_at.isoformat(),
        "activated_at": (
            zone_set.activated_at.isoformat() if zone_set.activated_at else None
        ),
        "zones": [zone_to_dict(zone) for zone in zones],
    }


@router.post("/sets", status_code=status.HTTP_201_CREATED)
def create_zone_set(
    test_id: int,
    session: Session = Depends(get_session),
):
    test = session.get(PerformanceTest, test_id)
    if test is None:
        raise HTTPException(status_code=404, detail="Performance test not found")

    if not test.is_validated:
        raise HTTPException(
            status_code=409,
            detail="The performance test must be validated first",
        )

    existing = session.scalar(
        select(TrainingZoneSet).where(TrainingZoneSet.test_id == test_id)
    )
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail="A zone set already exists for this performance test",
        )

    zone_set = TrainingZoneSet(
        test_id=test.id,
        test_type=test.test_type,
        reference_value=test.reference_value,
        reference_unit=test.reference_unit,
        calculation_method=get_calculation_method(test.test_type),
        calculation_version=CALCULATION_VERSION,
        is_active=False,
    )
    session.add(zone_set)
    session.flush()

    for item in calculate_zones(test.test_type, test.reference_value):
        session.add(
            TrainingZone(
                zone_set_id=zone_set.id,
                code=item["code"],
                name=item["name"],
                sort_order=item["sort_order"],
                lower_bound=item["lower_bound"],
                upper_bound=item["upper_bound"],
                unit=item["unit"],
                calculated_lower_bound=item["lower_bound"],
                calculated_upper_bound=item["upper_bound"],
                origin="calculated",
            )
        )

    session.commit()
    session.refresh(zone_set)
    return zone_set_to_dict(zone_set, session)


@router.get("/sets")
def list_zone_sets(
    test_type: str | None = None,
    session: Session = Depends(get_session),
):
    query = select(TrainingZoneSet).order_by(
        TrainingZoneSet.created_at.desc(),
        TrainingZoneSet.id.desc(),
    )
    if test_type is not None:
        query = query.where(TrainingZoneSet.test_type == test_type)

    return [
        zone_set_to_dict(zone_set, session)
        for zone_set in session.scalars(query).all()
    ]


@router.get("/active")
def get_active_zone_sets(session: Session = Depends(get_session)):
    query = (
        select(TrainingZoneSet)
        .where(TrainingZoneSet.is_active.is_(True))
        .order_by(TrainingZoneSet.test_type)
    )
    return [
        zone_set_to_dict(zone_set, session)
        for zone_set in session.scalars(query).all()
    ]


@router.post("/sets/{zone_set_id}/activate")
def activate_zone_set(
    zone_set_id: int,
    session: Session = Depends(get_session),
):
    zone_set = session.get(TrainingZoneSet, zone_set_id)
    if zone_set is None:
        raise HTTPException(status_code=404, detail="Zone set not found")

    session.query(TrainingZoneSet).filter(
        TrainingZoneSet.test_type == zone_set.test_type,
        TrainingZoneSet.is_active.is_(True),
        TrainingZoneSet.id != zone_set.id,
    ).update(
        {
            TrainingZoneSet.is_active: False,
        },
        synchronize_session=False,
    )

    zone_set.is_active = True
    zone_set.activated_at = datetime.now(UTC)
    session.commit()
    session.refresh(zone_set)

    return zone_set_to_dict(zone_set, session)


@router.patch("/sets/{zone_set_id}/zones/{code}")
def override_zone(
    zone_set_id: int,
    code: str,
    body: ZoneOverride,
    session: Session = Depends(get_session),
):
    zone_set = session.get(TrainingZoneSet, zone_set_id)
    if zone_set is None:
        raise HTTPException(status_code=404, detail="Zone set not found")

    if not zone_set.is_active:
        raise HTTPException(
            status_code=409,
            detail="Only zones in an active zone set can be overridden",
        )

    zone = session.scalar(
        select(TrainingZone).where(
            TrainingZone.zone_set_id == zone_set_id,
            TrainingZone.code == code,
        )
    )
    if zone is None:
        raise HTTPException(status_code=404, detail="Zone not found")

    zone.lower_bound = body.lower_bound
    zone.upper_bound = body.upper_bound
    zone.origin = "manual"
    zone.override_reason = body.reason

    session.commit()
    session.refresh(zone)

    return zone_to_dict(zone)
