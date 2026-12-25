from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db import get_session
from app.nutrition.meal_models import Meal
from app.nutrition.models import Recipe

router = APIRouter(prefix="/nutrition/meals", tags=["nutrition"])


class MealIn(BaseModel):
    day: date
    slot: Literal["breakfast", "lunch", "dinner", "snack"]
    recipe_id: int
    eaten: bool = False


class MealPatch(BaseModel):
    eaten: bool


def serialize(m: Meal) -> dict:
    return {"id": m.id, "day": m.day.isoformat(), "slot": m.slot, "title": m.recipe.name, "eaten": m.eaten}


def _get(session: Session, meal_id: int) -> Meal:
    meal = session.get(Meal, meal_id)
    if meal is None:
        raise HTTPException(404, "Meal not found")
    return meal


@router.get("")
def list_meals(from_day: date, to_day: date, session: Session = Depends(get_session)):
    query = (
        select(Meal).options(joinedload(Meal.recipe))
        .where(Meal.day >= from_day, Meal.day <= to_day).order_by(Meal.day, Meal.id)
    )
    return [serialize(m) for m in session.scalars(query)]


@router.post("", status_code=201)
def create_meal(body: MealIn, session: Session = Depends(get_session)):
    if session.get(Recipe, body.recipe_id) is None:
        raise HTTPException(404, "Recipe not found")
    meal = Meal(**body.model_dump())
    session.add(meal)
    session.commit()
    return serialize(meal)


@router.patch("/{meal_id}")
def patch_meal(meal_id: int, body: MealPatch, session: Session = Depends(get_session)):
    meal = _get(session, meal_id)
    meal.eaten = body.eaten
    session.commit()
    return serialize(meal)


@router.delete("/{meal_id}", status_code=204)
def delete_meal(meal_id: int, session: Session = Depends(get_session)):
    session.delete(_get(session, meal_id))
    session.commit()
