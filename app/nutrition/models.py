from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

NUTRIENTS = ("calories", "protein", "carbohydrates", "fat", "fiber", "sugars", "saturated_fat", "sodium")


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _num() -> Mapped[Decimal | None]:
    return mapped_column(Numeric(10, 3), nullable=True)


class FoodItem(Base):
    """Valeurs pour 100 g ou 100 ml (kcal, g ; sodium en mg). NULL = inconnu."""

    __tablename__ = "food_items"
    __table_args__ = (UniqueConstraint("source", "external_id", name="uq_food_source_external"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    name_search: Mapped[str] = mapped_column(String(255), index=True)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    barcode: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)
    source: Mapped[str] = mapped_column(String(16))  # ciqual | openfoodfacts | custom
    external_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    unit_type: Mapped[str] = mapped_column(String(2))  # g | ml
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    calories: Mapped[Decimal | None] = _num()
    protein: Mapped[Decimal | None] = _num()
    carbohydrates: Mapped[Decimal | None] = _num()
    fat: Mapped[Decimal | None] = _num()
    fiber: Mapped[Decimal | None] = _num()
    sugars: Mapped[Decimal | None] = _num()
    saturated_fat: Mapped[Decimal | None] = _num()
    sodium: Mapped[Decimal | None] = _num()
    approx_fields: Mapped[list] = mapped_column(JSON, default=list)  # « traces » ou « < x » stockés à 0
    is_edited: Mapped[bool] = mapped_column(Boolean, default=False)  # protège d'un réimport
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class Recipe(Base):
    __tablename__ = "recipes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    servings: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_now, onupdate=_now
    )

    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        back_populates="recipe",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint("servings > 0", name="ck_recipe_servings_positive"),
    )


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    food_item_id: Mapped[int] = mapped_column(
        ForeignKey("food_items.id"),
        nullable=False,
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)

    recipe: Mapped["Recipe"] = relationship(back_populates="ingredients")
    food: Mapped["FoodItem"] = relationship()

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_recipe_ingredient_quantity"),
    )


class BatchPreparation(Base):
    __tablename__ = "batch_preparations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Une préparation est soit une recette, soit un aliment préparé seul.
    recipe_id: Mapped[int | None] = mapped_column(
        ForeignKey("recipes.id"),
        nullable=True,
        index=True,
    )
    food_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("food_items.id"),
        nullable=True,
        index=True,
    )

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    quantity_prepared: Mapped[Decimal] = mapped_column(
        Numeric(10, 3), nullable=False
    )
    quantity_remaining: Mapped[Decimal] = mapped_column(
        Numeric(10, 3), nullable=False
    )
    unit: Mapped[str] = mapped_column(String(16), nullable=False)

    prepared_on: Mapped[date] = mapped_column(Date, nullable=False)
    expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    recipe: Mapped["Recipe | None"] = relationship()
    food: Mapped["FoodItem | None"] = relationship()

    consumptions: Mapped[list["BatchConsumption"]] = relationship(
        back_populates="preparation",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint(
            "(recipe_id IS NOT NULL AND food_item_id IS NULL) OR "
            "(recipe_id IS NULL AND food_item_id IS NOT NULL)",
            name="ck_batch_exactly_one_source",
        ),
        CheckConstraint(
            "quantity_prepared > 0 AND quantity_remaining >= 0 "
            "AND quantity_remaining <= quantity_prepared",
            name="ck_batch_quantities",
        ),
        CheckConstraint(
            "unit IN ('portion', 'g', 'ml')",
            name="ck_batch_unit",
        ),
        Index("ix_batch_prepared_on", "prepared_on"),
    )


class BatchConsumption(Base):
    __tablename__ = "batch_consumptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    preparation_id: Mapped[int] = mapped_column(
        ForeignKey("batch_preparations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    consumed_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    preparation: Mapped["BatchPreparation"] = relationship(
        back_populates="consumptions"
    )

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_consumption_quantity"),
    )
