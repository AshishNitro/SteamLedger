"""Start an analysis, run the engine, and keep the result."""

from collections.abc import Iterable
from dataclasses import asdict
from datetime import datetime
from uuid import UUID, uuid7

import numpy as np
import pandas as pd
from sqlalchemy import func, insert, literal, select
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.schemas import EventOut, RunKind
from app.db.models import (
    AnalysisRun,
    ColumnUnit,
    DataFile,
    DeviationRow,
    LabResult,
    Mapping,
    OperatingPeriod,
    QualityIssueRow,
    Reading,
    Review,
    Tag,
    TagMapping,
    User,
    now,
)
from app.db.session import new_session
from app.engine.meanings import MEANINGS
from app.engine.pipeline import ENGINE_VERSION, MissingMeasurements, NoReadings, analyze
from app.engine.rules import RuleSet
from app.engine.types import AnalysisInput, AnalysisResult, Event, Grade, Interval
from app.engine.units import to_canonical
from app.errors import Refused
from app.jobs.queue import enqueue

from .columns import setup_state
from .events import list_events
from .rules import rule_versions
from .tags import current_mapping

POSTGRES_EPOCH = np.datetime64("2000-01-01", "us")  # PostgreSQL sends a time as microseconds from here


def list_runs(db: Session, column: ColumnUnit) -> list[AnalysisRun]:
    newest = (
        select(AnalysisRun).where(AnalysisRun.column_id == column.id).order_by(AnalysisRun.created_at.desc())
    )
    parts = (AnalysisRun.created_by, AnalysisRun.mapping, AnalysisRun.rule_set)
    return list(db.scalars(newest.limit(50).options(*map(joinedload, parts))))


def _events_now(db: Session, column: ColumnUnit) -> list[dict]:
    return [EventOut.model_validate(event).model_dump(mode="json") for event in list_events(db, column)]


def settings_now(column: ColumnUnit) -> dict:
    """The column settings that a result depends on."""
    return {
        "grades": column.grades,
        "initial_grade": column.initial_grade,
        "lab_lag_minutes": column.lab_lag_minutes,
        "steam_cost_per_t": column.steam_cost_per_t,
        "currency": column.currency,
        "is_simulated": column.is_simulated,
    }


def runs_with_other_events(db: Session, column: ColumnUnit) -> set[UUID]:
    """Runs that did not use the present events. The database compares them, so it does not send them all."""
    other = AnalysisRun.events != _events_now(db, column)
    return set(db.scalars(select(AnalysisRun.id).where(AnalysisRun.column_id == column.id, other)))


def start_run(db: Session, column: ColumnUnit, user: User, kind: RunKind) -> AnalysisRun:
    # The lock keeps the status of every file until the job of this run is queued. Without it, a deletion
    # could come first, and the run would name a file that has no values.
    files = db.scalars(
        select(DataFile)
        .where(DataFile.column_id == column.id)
        .order_by(DataFile.uploaded_at)
        .with_for_update(read=True)
    ).all()
    state = setup_state(db, column)
    if state.files_pending:
        raise Refused(409, "files_pending", "Wait until all files are imported or deleted.")
    if kind == "full" and state.missing_required:
        labels = [MEANINGS[meaning].label for meaning in state.missing_required]
        raise Refused(
            409, "missing_measurements", "The analysis needs a tag for each required measurement.", labels
        )
    if not state.can_check_quality:
        raise Refused(409, "nothing_mapped", "Map at least one historian tag first.")

    rule_set = rule_versions(db, column)[0]
    run = AnalysisRun(
        column_id=column.id,
        kind=kind,
        created_by_id=user.id,
        engine_version=ENGINE_VERSION,
        mapping_id=current_mapping(db, column).id,
        rule_set_id=rule_set.id,
        rules_approved=rule_set.approved_at is not None,
        files=[
            {"id": str(file.id), "name": file.name, "sha256": file.sha256}
            for file in files
            if file.status == "imported"
        ],
        events=_events_now(db, column),
        accepted=[asdict(interval) for interval in _accepted_intervals(db, column)],
        settings=settings_now(column),
    )
    db.add(run)
    try:
        db.flush()
    except IntegrityError as error:
        raise Refused(409, "run_active", "An analysis of this column is already running.") from error
    run.job_id = enqueue(db, "analyze_run", column.id, run_id=str(run.id))
    db.commit()
    return run


def files_of_run(run: AnalysisRun) -> list[dict]:
    """The files that the run used, and if someone deleted them since."""
    present = {str(file.id) for file in run.column.files if file.status != "deleting"}
    return [file | {"deleted": file["id"] not in present} for file in run.files]


def execute(run_id: UUID) -> None:
    """Run by the worker. All results are saved in one transaction, so a crash leaves none of them."""
    with new_session() as db:
        run = db.get(AnalysisRun, run_id)
        if run is None or run.status in ("done", "failed"):
            return
        run.status = "running"
        db.commit()
        try:
            result = analyze(analysis_input(db, run))
            _save_result(db, run, result)
            run.status, run.finished_at = "done", now()
            db.commit()
        except (MissingMeasurements, NoReadings) as problem:
            _fail(db, run, str(problem))
        except Exception:
            _fail(db, run, "The analysis stopped because of an unexpected error. The data is unchanged.")
            raise


def _fail(db: Session, run: AnalysisRun, message: str) -> None:
    db.rollback()
    run.status, run.error, run.finished_at = "failed", message, now()
    db.commit()


def analysis_input(db: Session, run: AnalysisRun) -> AnalysisInput:
    """Rebuild the engine input from the copies that the run keeps."""
    items = mapped_tags(db, run)
    historian = {item.meaning: item for item in items if item.tag.source == "historian"}
    laboratory = {item.meaning: item for item in items if item.tag.source == "lab"}
    readings = pd.concat(
        {meaning: read_values(db, run, item) for meaning, item in historian.items()},
        axis="columns",
        sort=True,
    )
    lab = pd.concat(
        [_no_lab_results()]
        + [
            read_values(db, run, item)
            .rename_axis("sample_time")
            .reset_index(name="value")
            .assign(meaning=meaning)
            for meaning, item in laboratory.items()
        ],
        ignore_index=True,
    )
    settings = run.settings
    return AnalysisInput(
        readings=readings,
        lab=lab[["meaning", "sample_time", "value"]],
        events=tuple(
            Event(
                type=event["type"],
                start=pd.Timestamp(event["start"]),
                end=pd.Timestamp(event["end"]),
                grade=event["grade"],
                description=event["description"],
            )
            for event in run.events
        ),
        grades=tuple(Grade(**grade) for grade in settings["grades"]),
        initial_grade=settings["initial_grade"],
        rules=RuleSet(**run.rule_set.values),
        tags={item.meaning: item.tag.name for item in items},
        lab_lag_minutes=settings["lab_lag_minutes"],
        steam_cost_per_t=settings["steam_cost_per_t"],
        accepted=tuple(
            Interval(pd.Timestamp(interval["start"]), pd.Timestamp(interval["end"]))
            for interval in run.accepted
        ),
        kind=run.kind,
    )


def _no_lab_results() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "meaning": pd.Series(dtype="str"),
            "sample_time": pd.Series(dtype="datetime64[us, UTC]"),
            "value": pd.Series(dtype="float64"),
        }
    )


def mapped_tags(db: Session, run: AnalysisRun) -> list[TagMapping]:
    mapping = db.get(
        Mapping,
        run.mapping_id,
        options=[selectinload(Mapping.items).joinedload(TagMapping.tag).defer(Tag.spark)],
    )
    order = list(MEANINGS)
    return sorted(mapping.items, key=lambda item: order.index(item.meaning))


def read_values(
    db: Session,
    run: AnalysisRun,
    item: TagMapping,
    start: datetime | None = None,
    end: datetime | None = None,
) -> pd.Series:
    """Values of one tag in the standard unit, from the files of this run only."""
    table = Reading if item.tag.source == "historian" else LabResult
    # The database packs each column into one binary string. An object for each value is much slower.
    in_time_order = aggregate_order_by(literal(b""), table.ts)
    query = select(
        func.string_agg(func.timestamptz_send(table.ts), in_time_order),
        func.string_agg(func.float8send(table.value), in_time_order),
    ).where(table.tag_id == item.tag_id, table.data_file_id.in_([UUID(file["id"]) for file in run.files]))
    if start is not None and end is not None:
        query = query.where(table.ts >= start, table.ts <= end)
    times, values = (packed or b"" for packed in db.execute(query).one())
    index = pd.DatetimeIndex(POSTGRES_EPOCH + np.frombuffer(times, ">i8").astype("timedelta64[us]"), tz="UTC")
    raw = np.frombuffer(values, ">f8").astype(float)
    return pd.Series(to_canonical(raw, item.unit, item.meaning), index=index)


def _save_result(db: Session, run: AnalysisRun, result: AnalysisResult) -> None:
    summary = asdict(result.summary)
    run.summary = summary | {
        "currency": run.settings["currency"],
        "limits": [*_limits(run), *result.summary.limits],
    }
    run.tag_health = [asdict(health) for health in result.tag_health]
    run.balance = [asdict(point) for point in result.balance]
    run.exclusions = [asdict(exclusion) for exclusion in result.exclusions]
    _insert_all(db, QualityIssueRow, ({"run_id": run.id, **asdict(issue)} for issue in result.issues))

    ids = {deviation.index: uuid7() for deviation in result.deviations}
    _insert_all(
        db,
        DeviationRow,
        (
            {"id": ids[deviation.index], "run_id": run.id}
            | {name: value for name, value in asdict(deviation).items() if name != "periods"}
            for deviation in result.deviations
        ),
    )
    _insert_all(
        db,
        OperatingPeriod,
        (
            {"run_id": run.id, "deviation_id": ids.get(period.deviation)}
            | {name: value for name, value in asdict(period).items() if name != "deviation"}
            for period in result.periods
        ),
    )
    _carry_conclusions_over(db, run)


def _insert_all(db: Session, table: type, rows: Iterable[dict]) -> None:
    rows = list(rows)
    if rows:
        # Without this option, rows with a missing value in different columns become separate statements.
        db.execute(insert(table), rows, execution_options={"render_nulls": True})


def _limits(run: AnalysisRun) -> list[str]:
    limits = []
    if run.settings["is_simulated"]:
        limits.append("This is simulated data. It does not prove accuracy or savings.")
    if not run.rules_approved:
        limits.append("The rules are not approved by an engineer.")
    return limits


def _own_reviews(db: Session, column_id: UUID) -> list[tuple[Review, DeviationRow]]:
    """The latest conclusion that a person gave to each deviation, oldest first."""
    rows = db.execute(
        select(Review, DeviationRow)
        .join(DeviationRow, DeviationRow.id == Review.deviation_id)
        .join(AnalysisRun)
        .where(AnalysisRun.column_id == column_id, ~Review.carried_over)
        .order_by(Review.id)
    )
    latest = {}
    for review, deviation in rows:
        latest.pop(deviation.id, None)
        latest[deviation.id] = (review, deviation)
    return list(latest.values())


def _same_case(one: DeviationRow, other: DeviationRow) -> bool:
    """True for the same kind of deviation with an overlap of more than half of the longer one."""
    overlap = min(one.end, other.end) - max(one.start, other.start)
    return one.kind == other.kind and overlap > max(one.end - one.start, other.end - other.start) / 2


def _accepted_intervals(db: Session, column: ColumnUnit) -> list[Interval]:
    """Times that an engineer called normal. A later conclusion on the same case replaces an earlier one."""
    accepted: list[DeviationRow] = []
    for review, deviation in _own_reviews(db, column.id):
        accepted = [other for other in accepted if not _same_case(other, deviation)]
        if review.conclusion == "false":
            accepted.append(deviation)
    return [Interval(deviation.start, deviation.end) for deviation in accepted]


def _carry_conclusions_over(db: Session, run: AnalysisRun) -> None:
    reviews = _own_reviews(db, run.column_id)
    for deviation in db.scalars(select(DeviationRow).where(DeviationRow.run_id == run.id)):
        for review, reviewed in reversed(reviews):
            if _same_case(deviation, reviewed):
                db.add(
                    Review(
                        deviation_id=deviation.id,
                        conclusion=review.conclusion,
                        comment=review.comment,
                        minutes_spent=review.minutes_spent,
                        reviewed_by_id=review.reviewed_by_id,
                        reviewed_at=review.reviewed_at,
                        carried_over=True,
                    )
                )
                break
