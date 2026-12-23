from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_session
from app.nutrition import foods
from app.nutrition.models import NUTRIENTS, FoodItem

router = APIRouter(prefix="/nutrition/foods", tags=["nutrition"])

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Value = Annotated[Decimal | None, Field(ge=0, le=100000, max_digits=10, decimal_places=3)]


class FoodPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name | None = None
    brand: str | None = Field(default=None, max_length=120)
    barcode: str | None = Field(default=None, pattern=r"^\d{8,14}$")
    unit_type: Literal["g", "ml"] | None = None
    calories: Value = None
    protein: Value = None
    carbohydrates: Value = None
    fat: Value = None
    fiber: Value = None
    sugars: Value = None
    saturated_fat: Value = None
    sodium: Value = None


class FoodIn(FoodPatch):
    name: Name
    unit_type: Literal["g", "ml"] = "g"


def serialize(f: FoodItem) -> dict:
    out = {k: getattr(f, k) for k in ("id", "name", "brand", "barcode", "source", "unit_type", "category", "approx_fields")}
    out |= {k: None if (v := getattr(f, k)) is None else float(v) for k in NUTRIENTS}
    out["complete"] = all(out[k] is not None for k in ("calories", "protein", "carbohydrates", "fat"))
    return out


def _get(session: Session, food_id: int) -> FoodItem:
    f = session.get(FoodItem, food_id)
    if f is None or f.archived_at:
        raise HTTPException(404, "Aliment introuvable")
    return f


def _commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "Ce code-barres existe déjà.") from None


@router.get("")
def list_foods(q: str = "", source: Literal["ciqual", "openfoodfacts", "custom"] | None = None,
               limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0),
               session: Session = Depends(get_session)):
    return [serialize(f) for f in foods.search(session, q, source, limit, offset)]


@router.get("/{food_id}")
def read_food(food_id: int, session: Session = Depends(get_session)):
    return serialize(_get(session, food_id))


@router.post("", status_code=201)
def create_food(body: FoodIn, session: Session = Depends(get_session)):
    f = FoodItem(**body.model_dump(), source="custom", name_search=foods.fold(body.name))
    session.add(f)
    _commit(session)
    return serialize(f)


@router.patch("/{food_id}")
def patch_food(food_id: int, body: FoodPatch, session: Session = Depends(get_session)):
    f = _get(session, food_id)
    changes = body.model_dump(exclude_unset=True)
    if any(k in changes and changes[k] is None for k in ("name", "unit_type")):
        raise HTTPException(422, "name et unit_type ne peuvent pas être vides")
    changed = {k for k, v in changes.items() if getattr(f, k) != v}
    for k in changed:
        setattr(f, k, changes[k])
    if changed:
        f.name_search, f.is_edited = foods.fold(f.name), True
        f.approx_fields = [k for k in f.approx_fields if k not in changed]
    _commit(session)
    return serialize(f)


@router.delete("/{food_id}", status_code=204)
def delete_food(food_id: int, session: Session = Depends(get_session)):
    """Archivage : l'historique garde ses références."""
    f = _get(session, food_id)
    f.archived_at, f.barcode = datetime.now(UTC).replace(tzinfo=None), None
    session.commit()
