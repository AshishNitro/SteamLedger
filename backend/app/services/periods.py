"""Operating periods, as the screens and the report show them."""

from uuid import UUID

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.api.schemas import PeriodOut
from app.db.models import DeviationRow, OperatingPeriod

# Each field of PeriodOut that is not a column with the same name. The database picks the few metrics that are
# shown, because it takes longer to load all of them for each period.
_FIELDS = {
    "id": OperatingPeriod.index,
    "comparable_count": func.cardinality(OperatingPeriod.comparables),
    "purity": OperatingPeriod.metrics["distillate_purity"].as_float(),
} | {
    name: OperatingPeriod.metrics[name].as_float()
    for name in ("specific_steam", "steam_flow", "feed_flow", "column_pressure", "feed_composition")
}
_SHOWN = [
    _FIELDS[name].label(name) if name in _FIELDS else getattr(OperatingPeriod, name)
    for name in PeriodOut.model_fields
]


def list_periods(db: Session, run_id: UUID, *conditions: ColumnElement[bool]) -> list[PeriodOut]:
    rows = db.execute(
        select(*_SHOWN).where(OperatingPeriod.run_id == run_id, *conditions).order_by(OperatingPeriod.index)
    )
    return [PeriodOut(**row) for row in rows.mappings()]


def comparable_periods(db: Session, deviation: DeviationRow) -> list[PeriodOut]:
    return list_periods(db, deviation.run_id, OperatingPeriod.index.in_(deviation.comparables))
