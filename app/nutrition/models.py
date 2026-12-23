from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, DateTime, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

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
