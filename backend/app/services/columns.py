from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.schemas import ColumnIn, ColumnOut, ColumnPatch, ColumnSummaryOut, SetupOut, SiteIn
from app.db.models import (
    AnalysisRun,
    ColumnUnit,
    DataFile,
    DeviationRow,
    Mapping,
    PlantEvent,
    Review,
    Site,
    SiteMember,
    Tag,
    User,
)
from app.engine.meanings import MEANINGS, REQUIRED
from app.errors import Refused
from app.storage import get_storage

from .rules import default_rules
from .tags import current_mappings
from .times import timezones


def create_site(db: Session, user: User, body: SiteIn) -> Site:
    site = Site(organization_id=user.organization_id, name=body.name, location=body.location)
    db.add(site)
    try:
        db.flush()
    except IntegrityError as error:
        raise Refused(409, "name_taken", "Your organization already has a site with this name.") from error
    db.add(SiteMember(site_id=site.id, user_id=user.id))
    db.commit()
    return site


def create_column(db: Session, site: Site, user: User, body: ColumnIn) -> ColumnUnit:
    if body.timezone not in timezones():
        raise Refused(422, "unknown_timezone", "Choose a time zone from the list, for example Europe/Berlin.")
    column = ColumnUnit(site_id=site.id, **body.model_dump())
    _check_grades(column)
    db.add(column)
    _flush(db)
    db.add(default_rules(column, user))
    db.commit()
    return column


def update_column(db: Session, column: ColumnUnit, body: ColumnPatch) -> ColumnUnit:
    for name, value in body.model_dump(exclude_unset=True).items():
        if value is None and name not in ("steam_cost_per_t", "currency"):
            raise Refused(422, "invalid_input", f"{name} cannot be empty.")
        setattr(column, name, value)
    _check_grades(column)
    _flush(db)
    db.commit()
    return column


def _check_not_busy(db: Session, column_ids: list[UUID]) -> None:
    if not column_ids:
        return
    busy_run = db.scalar(
        select(AnalysisRun.id)
        .where(AnalysisRun.column_id.in_(column_ids), AnalysisRun.status.in_(("queued", "running")))
        .limit(1)
    )
    if busy_run is not None:
        raise Refused(409, "run_active", "Wait until the running analysis finishes. Then delete it.")
    busy_file = db.scalar(
        select(DataFile.id)
        .where(
            DataFile.column_id.in_(column_ids),
            DataFile.status.in_(("queued", "importing"))
            | ((DataFile.status == "deleting") & DataFile.error.is_(None)),
        )
        .limit(1)
    )
    if busy_file is not None:
        raise Refused(409, "file_pending", "Wait until all files are imported or deleted. Then delete it.")


def _remove_columns_data(db: Session, column_ids: list[UUID]) -> list[str]:
    if not column_ids:
        return []
    keys = list(db.scalars(select(DataFile.storage_key).where(DataFile.column_id.in_(column_ids))))
    # analysis_run references mapping and rule_set without ON DELETE CASCADE.
    db.execute(delete(AnalysisRun).where(AnalysisRun.column_id.in_(column_ids)))
    return keys


def _delete_stored_files(keys: list[str]) -> None:
    storage = get_storage()
    for key in keys:
        storage.delete(key)


def delete_column(db: Session, column: ColumnUnit) -> None:
    _check_not_busy(db, [column.id])
    keys = _remove_columns_data(db, [column.id])
    db.delete(column)
    db.flush()
    _delete_stored_files(keys)
    db.commit()


def delete_site(db: Session, site: Site) -> None:
    column_ids = list(db.scalars(select(ColumnUnit.id).where(ColumnUnit.site_id == site.id)))
    _check_not_busy(db, column_ids)
    keys = _remove_columns_data(db, column_ids)
    db.delete(site)
    db.flush()
    _delete_stored_files(keys)
    db.commit()


def _flush(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError as error:
        raise Refused(409, "name_taken", "This site already has a column with this name.") from error


def _check_grades(column: ColumnUnit) -> None:
    names = [grade["name"] for grade in column.grades]
    if len(set(names)) != len(names):
        raise Refused(422, "invalid_grades", "Each grade needs a different name.")
    if column.initial_grade not in names:
        raise Refused(422, "invalid_grades", "The initial grade must be one of the grades.")
    if (column.steam_cost_per_t is None) != (column.currency is None):
        raise Refused(422, "invalid_cost", "Enter both the steam cost and its currency, or neither.")


def setup_state(db: Session, column: ColumnUnit) -> SetupOut:
    return _setup_states(db, [column.id])[column.id]


def _setup_states(db: Session, ids: list[UUID]) -> dict[UUID, SetupOut]:
    files: dict[UUID, dict[str, int]] = {id: {} for id in ids}
    for id, status, count in db.execute(
        select(DataFile.column_id, DataFile.status, func.count())
        .where(DataFile.column_id.in_(ids))
        .group_by(DataFile.column_id, DataFile.status)
    ):
        files[id][status] = count
    tags, events = (
        dict(
            db.execute(
                select(table.column_id, func.count())
                .where(table.column_id.in_(ids))
                .group_by(table.column_id)
            ).all()
        )
        for table in (Tag, PlantEvent)
    )
    mappings = current_mappings(db, ids)
    return {id: _setup(files[id], tags.get(id, 0), events.get(id, 0), mappings.get(id)) for id in ids}


def _setup(files: dict[str, int], tags: int, events: int, mapping: Mapping | None) -> SetupOut:
    pending = sum(files.get(status, 0) for status in ("queued", "importing", "deleting"))
    # A tag has no values after someone deleted its only file.
    mapped = {item.meaning for item in mapping.items if item.tag.count} if mapping else set()
    missing = [meaning for meaning in REQUIRED if meaning not in mapped]
    return SetupOut(
        files_imported=files.get("imported", 0),
        files_pending=pending,
        files_failed=files.get("failed", 0),
        tags_found=tags,
        tags_mapped=len(mapped),
        mapping_version=mapping.version if mapping else None,
        missing_required=missing,
        events=events,
        can_analyze=not missing and not pending,
        can_check_quality=not pending and any(MEANINGS[meaning].source == "historian" for meaning in mapped),
    )


def summarize(db: Session, columns: list[ColumnUnit]) -> dict[UUID, ColumnSummaryOut]:
    """Summaries by column id. The number of queries is the same for one column and for a hundred."""
    ids = [column.id for column in columns]
    setups = _setup_states(db, ids)
    data_ranges = {
        id: (first, last)
        for id, first, last in db.execute(
            select(Tag.column_id, func.min(Tag.first), func.max(Tag.last))
            .where(Tag.column_id.in_(ids), Tag.source == "historian")
            .group_by(Tag.column_id)
        )
    }
    runs = _latest_full_runs(db, ids)
    open_deviations = _open_deviations(db, [run.id for run in runs.values()])
    results = ("deviations", "watch_items", "off_spec_warnings", "excess_steam_t", "usable_share")
    summaries = {}
    for column in columns:
        first, last = data_ranges.get(column.id, (None, None))
        run = runs.get(column.id)
        summaries[column.id] = ColumnSummaryOut.of(
            column,
            data_start=first,
            data_end=last,
            setup=setups[column.id],
            latest_run_id=run and run.id,
            latest_run_at=run and run.finished_at,
            open_deviations=run and open_deviations.get(run.id, 0),
            **{name: run and run.summary[name] for name in results},
        )
    return summaries


def _latest_full_runs(db: Session, ids: list[UUID]) -> dict[UUID, AnalysisRun]:
    latest = (
        select(AnalysisRun.id)
        .where(
            AnalysisRun.column_id == ColumnUnit.id, AnalysisRun.kind == "full", AnalysisRun.status == "done"
        )
        .order_by(AnalysisRun.created_at.desc())
        .limit(1)
        .correlate(ColumnUnit)
        .scalar_subquery()
    )
    runs = select(AnalysisRun).join(ColumnUnit, AnalysisRun.id == latest).where(ColumnUnit.id.in_(ids))
    return {run.column_id: run for run in db.scalars(runs)}


def _open_deviations(db: Session, run_ids: list[UUID]) -> dict[UUID, int]:
    """The number of deviations to investigate that have no conclusion, for each run that has some."""
    return dict(
        db.execute(
            select(DeviationRow.run_id, func.count())
            .where(
                DeviationRow.run_id.in_(run_ids),
                DeviationRow.level == "investigate",
                ~select(Review).where(Review.deviation_id == DeviationRow.id).exists(),
            )
            .group_by(DeviationRow.run_id)
        ).all()
    )


def active_run_id(db: Session, column: ColumnUnit) -> UUID | None:
    is_active = AnalysisRun.status.in_(("queued", "running"))
    return db.scalar(select(AnalysisRun.id).where(AnalysisRun.column_id == column.id, is_active))


def describe(db: Session, column: ColumnUnit) -> ColumnOut:
    return ColumnOut.of(
        column,
        **dict(summarize(db, [column])[column.id]),
        site_name=column.site.name,
        active_run_id=active_run_id(db, column),
    )
