
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db import get_session
from app.nutrition.batch_models import (
    BatchConsumption,
    BatchPreparation,
    Recipe,
    RecipeIngredient,
)
from app.nutrition.models import FoodItem

router = APIRouter(prefix="/nutrition", tags=["nutrition"])


# -------------------------------------------------------------------
# Schemas
# -------------------------------------------------------------------

class IngredientIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    food_item_id: int = Field(gt=0)
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)


class RecipeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    description: str | None = None
    instructions: str | None = None
    servings: int = Field(default=1, ge=1, le=100)
    ingredients: list[IngredientIn] = Field(min_length=1)


class BatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipe_id: int = Field(gt=0)
    quantity_prepared: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    unit: Literal["portion", "g", "ml"] = "portion"
    prepared_on: date = Field(default_factory=date.today)
    expires_on: date | None = None
    notes: str | None = None


class ConsumeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    notes: str | None = None


# -------------------------------------------------------------------
# Serialization
# -------------------------------------------------------------------

def serialize_recipe(recipe: Recipe) -> dict:
    return {
        "id": recipe.id,
        "name": recipe.name,
        "description": recipe.description,
        "instructions": recipe.instructions,
        "servings": recipe.servings,
        "ingredients": [
            {
                "food_item_id": ingredient.food_item_id,
                "quantity": float(ingredient.quantity),
                "food": {
                    "id": ingredient.food.id,
                    "name": ingredient.food.name,
                    "unit_type": ingredient.food.unit_type,
                },
            }
            for ingredient in recipe.ingredients
        ],
    }


def serialize_batch(batch: BatchPreparation) -> dict:
    return {
        "id": batch.id,
        "recipe_id": batch.recipe_id,
        "name": batch.recipe.name,
        "quantity_prepared": float(batch.quantity_prepared),
        "quantity_remaining": float(batch.quantity_remaining),
        "unit": batch.unit,
        "prepared_on": batch.prepared_on.isoformat(),
        "expires_on": batch.expires_on.isoformat() if batch.expires_on else None,
        "notes": batch.notes,
    }


# -------------------------------------------------------------------
# Recipes
# -------------------------------------------------------------------

@router.get("/recipes")
def list_recipes(session: Session = Depends(get_session)):
    recipes = session.scalars(
        select(Recipe)
        .options(
            joinedload(Recipe.ingredients).joinedload(RecipeIngredient.food)
        )
        .order_by(Recipe.name)
    ).unique().all()

    return [serialize_recipe(recipe) for recipe in recipes]


@router.post("/recipes", status_code=201)
def create_recipe(
    body: RecipeIn,
    session: Session = Depends(get_session),
):
    # Vérifie que tous les aliments existent et ne sont pas archivés.
    food_ids = {item.food_item_id for item in body.ingredients}
    foods = session.scalars(
        select(FoodItem).where(
            FoodItem.id.in_(food_ids),
            FoodItem.archived_at.is_(None),
        )
    ).all()

    foods_by_id = {food.id: food for food in foods}
    missing = food_ids - foods_by_id.keys()

    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown or archived food IDs: {sorted(missing)}",
        )

    recipe = Recipe(
        name=body.name.strip(),
        description=body.description,
        instructions=body.instructions,
        servings=body.servings,
    )

    for item in body.ingredients:
        recipe.ingredients.append(
            RecipeIngredient(
                food_item_id=item.food_item_id,
                quantity=item.quantity,
            )
        )

    session.add(recipe)
    session.commit()

    recipe = session.scalars(
        select(Recipe)
        .where(Recipe.id == recipe.id)
        .options(
            joinedload(Recipe.ingredients).joinedload(RecipeIngredient.food)
        )
    ).unique().one()

    return serialize_recipe(recipe)


# -------------------------------------------------------------------
# Batch cooking
# -------------------------------------------------------------------

@router.get("/batches")
def list_batches(session: Session = Depends(get_session)):
    batches = session.scalars(
        select(BatchPreparation)
        .options(joinedload(BatchPreparation.recipe))
        .order_by(
            BatchPreparation.expires_on.is_(None),
            BatchPreparation.expires_on,
            BatchPreparation.prepared_on.desc(),
        )
    ).unique().all()

    return [serialize_batch(batch) for batch in batches]


@router.post("/batches", status_code=201)
def create_batch(
    body: BatchIn,
    session: Session = Depends(get_session),
):
    recipe = session.get(Recipe, body.recipe_id)
    if recipe is None:
        raise HTTPException(404, "Recipe not found")

    if body.expires_on and body.expires_on < body.prepared_on:
        raise HTTPException(
            422,
            "Expiration date cannot be before preparation date",
        )

    batch = BatchPreparation(
        recipe_id=recipe.id,
        food_item_id=None,
        name=recipe.name,
        quantity_prepared=body.quantity_prepared,
        quantity_remaining=body.quantity_prepared,
        unit=body.unit,
        prepared_on=body.prepared_on,
        expires_on=body.expires_on,
        notes=body.notes,
    )

    session.add(batch)
    session.commit()
    session.refresh(batch)

    return serialize_batch(batch)


@router.post("/batches/{batch_id}/consume")
def consume_batch(
    batch_id: int,
    body: ConsumeIn,
    session: Session = Depends(get_session),
):
    # Verrouille la ligne pour éviter deux consommations concurrentes
    # qui feraient passer le stock sous zéro.
    batch = session.scalar(
        select(BatchPreparation)
        .where(BatchPreparation.id == batch_id)
        .with_for_update()
    )

    if batch is None:
        raise HTTPException(404, "Batch not found")

    if body.quantity > batch.quantity_remaining:
        raise HTTPException(
            422,
            f"Insufficient stock. Remaining: {batch.quantity_remaining}",
        )

    batch.quantity_remaining -= body.quantity

    session.add(
        BatchConsumption(
            preparation_id=batch.id,
            quantity=body.quantity,
            notes=body.notes,
        )
    )

    session.commit()
    session.refresh(batch)

    return {
        "id": batch.id,
        "quantity_remaining": float(batch.quantity_remaining),
        "unit": batch.unit,
    }
