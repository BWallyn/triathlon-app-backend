import unicodedata

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.nutrition.models import FoodItem


def fold(text: str) -> str:
    """Minuscules sans accents (identique sur SQLite et PostgreSQL)."""
    text = text.lower().replace("œ", "oe").replace("æ", "ae")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def search(session: Session, q: str, source: str | None, limit: int, offset: int) -> list[FoodItem]:
    stmt = select(FoodItem).where(FoodItem.archived_at.is_(None))
    for word in fold(q).split():
        stmt = stmt.where(FoodItem.name_search.contains(word, autoescape=True))
    if source:
        stmt = stmt.where(FoodItem.source == source)
    order = (FoodItem.source != "custom", func.length(FoodItem.name), FoodItem.name)
    return list(session.scalars(stmt.order_by(*order).limit(limit).offset(offset)))
