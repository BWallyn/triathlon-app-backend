
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db import get_session
from app.nutrition.models import (
    BatchConsumption,
    BatchPreparation,
    FoodItem,
    Recipe,
    RecipeIngredient,
)

router = APIRouter(prefix="/nutrition", tags=["nutrition"])


class IngredientIn(BaseModel):
    food_item_id: int
    quantity: Decimal = Field(gt=0, le=1000000)


class RecipeIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = None
    instructions: str | None = None
    servings: int = Field(default=1, ge=1, le=1000)
    ingredients: list[IngredientIn] = Field(min_length=1)


class BatchIn(BaseModel):
    recipe_id: int | None = None
    food_item_id: int | None = None
    name: str | None = None
    quantity: Decimal = Field(gt=0, le=1000000)
    unit: Literal["portion", "g", "ml"]
    prepared_on: date
    expires_on: date | None = None
    notes: str | None = None


class ConsumeIn(BaseModel):
    quantity: Decimal = Field(gt=0)
    notes: str | None = None


def recipe_output(recipe: Recipe) -> dict:
    ingredients = []
    for item in recipe.ingredients:
        ingredients.append({
            "id": item.id,
            "food_item_id": item.food_item_id,
            "food_name": item.food.name,
            "quantity": float(item.quantity),
            "unit": item.food.unit_type,
        })

    return {
        "id": recipe.id,
        "name": recipe.name,
        "description": recipe.description,
        "instructions": recipe.instructions,
        "servings": recipe.servings,
        "ingredients": ingredients,
    }


def batch_output(batch: BatchPreparation) -> dict:
    return {
        "id": batch.id,
        "recipe_id": batch.recipe_id,
        "food_item_id": batch.food_item_id,
        "name": batch.name,
        "quantity_prepared": float(batch.quantity_prepared),
        "quantity_remaining": float(batch.quantity_remaining),
        "unit": batch.unit,
        "prepared_on": batch.prepared_on.isoformat(),
        "expires_on": (
            batch.expires_on.isoformat() if batch.expires_on else None
        ),
        "notes": batch.notes,
    }


@router.post("/recipes", status_code=201)
def create_recipe(
    body: RecipeIn,
    session: Session = Depends(get_session),
):
    ids = {item.food_item_id for item in body.ingredients}
    foods = session.scalars(
        select(FoodItem).where(
            FoodItem.id.in_(ids),
            FoodItem.archived_at.is_(None),
        )
    ).all()
    food_map = {food.id: food for food in foods}

    if len(food_map) != len(ids):
        raise HTTPException(422, "Un ou plusieurs aliments sont introuvables.")

    recipe = Recipe(
        name=body.name.strip(),
        description=body.description,
        instructions=body.instructions,
        servings=body.servings,
    )

    for item in body.ingredients:
        food = food_map[item.food_item_id]
        if food.unit_type not in ("g", "ml"):
            raise HTTPException(422, "Unité d'aliment non prise en charge.")
        recipe.ingredients.append(
            RecipeIngredient(
                food_item_id=food.id,
                quantity=item.quantity,
            )
        )

    session.add(recipe)
    session.commit()
    session.refresh(recipe)

    return recipe_output(recipe)


@router.get("/recipes")
def list_recipes(session: Session = Depends(get_session)):
    recipes = session.scalars(
        select(Recipe)
        .options(
            selectinload(Recipe.ingredients)
            .selectinload(RecipeIngredient.food)
        )
        .order_by(Recipe.name)
    ).all()

    return [recipe_output(recipe) for recipe in recipes]


@router.post("/batches", status_code=201)
def create_batch(
    body: BatchIn,
    session: Session = Depends(get_session),
):
    if (body.recipe_id is None) == (body.food_item_id is None):
        raise HTTPException(
            422, "Choisir exactement une recette ou un aliment."
        )

    if body.expires_on and body.expires_on < body.prepared_on:
        raise HTTPException(
            422, "La péremption ne peut pas précéder la préparation."
        )

    if body.recipe_id is not None:
        recipe = session.get(Recipe, body.recipe_id)
        if recipe is None:
            raise HTTPException(404, "Recette introuvable.")
        if body.unit != "portion":
            raise HTTPException(
                422, "Une préparation de recette se compte en portions."
            )
        name = body.name or recipe.name
        recipe_id = recipe.id
        food_item_id = None
    else:
        food = session.get(FoodItem, body.food_item_id)
        if food is None or food.archived_at is not None:
            raise HTTPException(404, "Aliment introuvable.")
        if body.unit != food.unit_type:
            raise HTTPException(
                422, f"Cet aliment doit être mesuré en {food.unit_type}."
            )
        name = body.name or food.name
        recipe_id = None
        food_item_id = food.id

    batch = BatchPreparation(
        recipe_id=recipe_id,
        food_item_id=food_item_id,
        name=name.strip(),
        quantity_prepared=body.quantity,
        quantity_remaining=body.quantity,
        unit=body.unit,
        prepared_on=body.prepared_on,
        expires_on=body.expires_on,
        notes=body.notes,
    )

    session.add(batch)
    session.commit()
    session.refresh(batch)
    return batch_output(batch)


@router.get("/batches")
def list_batches(session: Session = Depends(get_session)):
    batches = session.scalars(
        select(BatchPreparation)
        .where(BatchPreparation.quantity_remaining > 0)
        .order_by(
            BatchPreparation.expires_on.asc().nulls_last(),
            BatchPreparation.prepared_on.asc(),
        )
    ).all()

    return [batch_output(batch) for batch in batches]


@router.post("/batches/{batch_id}/consume")
def consume_batch(
    batch_id: int,
    body: ConsumeIn,
    session: Session = Depends(get_session),
):
    batch = session.scalar(
        select(BatchPreparation)
        .where(BatchPreparation.id == batch_id)
        .with_for_update()
    )

    if batch is None:
        raise HTTPException(404, "Préparation introuvable.")

    if body.quantity > batch.quantity_remaining:
        raise HTTPException(
            409,
            f"Stock insuffisant : {batch.quantity_remaining} {batch.unit} disponibles.",
        )

    batch.quantity_remaining -= body.quantity
    batch.consumptions.append(
        BatchConsumption(
            quantity=body.quantity,
            notes=body.notes,
        )
    )

    session.commit()
    session.refresh(batch)
    return batch_output(batch)
