"""Import de la table Ciqual (xlsx ANSES). openpyxl requis : `uv run --with openpyxl ...`.

    python -m scripts.import_ciqual Table_Ciqual.xlsx [--dry-run]

Idempotent ; les aliments modifiés dans l'app ne sont pas écrasés.
"""

import argparse
import re
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.nutrition.foods import fold
from app.nutrition.models import FoodItem

# champ -> début(s) d'en-tête, par ordre de préférence
COLUMNS = {
    "calories": ("energy, regulation eu no 1169 2011 (kcal", "energy, n x jones' factor, with fibres (kcal"),
    "protein": ("protein (g",), "carbohydrates": ("carbohydrate (g",), "fat": ("fat (g",),
    "fiber": ("fibres (g",), "sugars": ("sugars (g",), "saturated_fat": ("fa saturated",),
    "sodium": ("sodium (mg",),
}


def parse(value) -> tuple[Decimal | None, bool]:
    """(valeur, approchée). « - » ou vide = inconnu ; « traces » et « < x » = 0 approché."""
    s = "" if value is None else str(value).strip().lower().replace(",", ".")
    if s in ("", "-"):
        return None, False
    if s == "traces" or s.startswith("<"):
        return Decimal(0), True
    return Decimal(s).quantize(Decimal("0.001")), False


def _norm(header) -> str:
    # les en-têtes ANSES contiennent des retours à la ligne à la place des espaces et des « / »
    return re.sub(r"\s+", " ", str(header)).strip().lower()


def read(path: str):
    import openpyxl

    rows = openpyxl.load_workbook(path, read_only=True)["food composition"].iter_rows(values_only=True)
    head = [_norm(h) for h in next(rows)]

    def col(prefix):
        return next(i for i, h in enumerate(head) if h.startswith(prefix))

    idx = {k: [col(p) for p in v] for k, v in COLUMNS.items()}
    code, name, group = col("alim_code"), col("alim_nom_"), col("alim_grp_nom_")
    for r in rows:
        if r[code] is None:
            continue
        values, approx = {}, []
        for field, cols in idx.items():
            for i in cols:
                values[field], is_approx = parse(r[i])
                if values[field] is not None:
                    break
            if is_approx:
                approx.append(field)
        cat = str(r[group]).strip()
        yield str(r[code]).strip(), str(r[name]).strip(), None if cat == "-" else cat[:120], values, approx


def run(session: Session, records) -> dict:
    known = {f.external_id: f for f in session.scalars(select(FoodItem).where(FoodItem.source == "ciqual"))}
    stats = {"created": 0, "updated": 0, "kept_edited": 0}
    for code, name, category, values, approx in records:
        f = known.get(code)
        if f and f.is_edited:
            stats["kept_edited"] += 1
            continue
        stats["updated" if f else "created"] += 1
        if not f:
            f = FoodItem(source="ciqual", external_id=code, unit_type="g")
            session.add(f)
        data = {"name": name[:255], "name_search": fold(name)[:255], "category": category,
                "approx_fields": approx, **values}
        for k, v in data.items():
            setattr(f, k, v)
    return stats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    engine = get_engine()
    print("Base :", engine.url.render_as_string(hide_password=True))
    with Session(engine) as s:
        stats = run(s, read(args.file))
        if args.dry_run:
            s.rollback()
        else:
            s.commit()
    print(stats, "(DRY-RUN)" if args.dry_run else "")


if __name__ == "__main__":
    main()
