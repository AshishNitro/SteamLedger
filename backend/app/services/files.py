"""Upload and import of plant files."""

from collections.abc import Callable
from dataclasses import asdict
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import BinaryIO
from uuid import UUID, uuid4

import pandas as pd
import pyarrow as pa
from pyarrow.csv import WriteOptions, write_csv
from sqlalchemy import delete, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError, InvalidRequestError
from sqlalchemy.orm import Session, joinedload

from app.api.schemas import FileKind
from app.db.models import ColumnUnit, DataFile, PlantEvent, Tag, TagInfo, TagMapping, User
from app.db.session import new_session
from app.engine.types import Event
from app.errors import Refused, not_found
from app.importer.events import parse_events
from app.importer.historian import parse_historian
from app.importer.lab import parse_lab
from app.importer.tag_list import parse_tag_list
from app.importer.types import DateOrder, EventsImport, ImportProblem, ImportReport
from app.jobs.queue import enqueue
from app.storage import get_storage

from .events import list_events
from .tags import ask_again

SUFFIXES = (".csv", ".txt", ".xlsx")
ZIP_START = b"PK\x03\x04"  # an .xlsx file is a ZIP file
DELETION_STOPPED = "The deletion stopped. Delete the file again."
VALUE_TABLES = {"historian": "reading", "lab": "lab_result"}


def list_files(db: Session, column: ColumnUnit) -> list[DataFile]:
    return list(
        db.scalars(
            select(DataFile)
            .where(DataFile.column_id == column.id)
            .order_by(DataFile.uploaded_at.desc())
            .options(joinedload(DataFile.uploaded_by))
        )
    )


def receive(
    db: Session,
    column: ColumnUnit,
    user: User,
    kind: FileKind,
    date_order: DateOrder,
    file_name: str,
    content: BinaryIO,
) -> tuple[DataFile, bool]:
    """Store an upload and queue its import. The flag is True when the column already has this file."""
    name = _clean_name(file_name)
    suffix = PurePosixPath(name).suffix.lower()
    _check_type(suffix, content)

    storage = get_storage()
    key = f"{uuid4().hex}{suffix}"
    size_bytes, sha256 = storage.save(key, content)
    file = DataFile(
        column_id=column.id,
        kind=kind,
        name=name,
        storage_key=key,
        size_bytes=size_bytes,
        sha256=sha256,
        date_order=date_order,
        uploaded_by_id=user.id,
    )
    db.add(file)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        storage.delete(key)
        same_content = select(DataFile).where(
            DataFile.column_id == column.id,
            DataFile.kind == kind,
            DataFile.sha256 == sha256,
            DataFile.status.not_in(("failed", "deleting")),
        )
        return db.scalars(same_content).one(), True
    file.job_id = enqueue(db, "import_file", column.id, file_id=str(file.id))
    db.commit()
    return file, False


def _clean_name(file_name: str) -> str:
    last_part = file_name.replace("\\", "/").rsplit("/", 1)[-1]
    return "".join(character for character in last_part if character.isprintable())[-200:]


def _check_type(suffix: str, content: BinaryIO) -> None:
    if suffix not in SUFFIXES:
        raise Refused(415, "wrong_type", "Upload a CSV, TXT, or Excel (.xlsx) file.")
    start = content.read(len(ZIP_START))
    content.seek(0)
    if not start:
        raise Refused(422, "empty_file", "The file is empty.")
    if (start == ZIP_START) != (suffix == ".xlsx"):
        raise Refused(415, "wrong_type", "The content does not match the file type. Export the file again.")


def import_file(file_id: UUID) -> None:
    """Run by the worker. It is safe to run again after a crash."""
    with new_session() as db:
        file = db.get(DataFile, file_id)
        if file is None or file.status in ("imported", "failed", "deleting"):
            return
        file.status = "importing"
        db.commit()
        try:
            with get_storage().local_copy(file.storage_key) as path:
                file.report = _IMPORTS[file.kind](db, file, path)
            file.status = "imported"
            db.commit()
        except ImportProblem as problem:
            _fail(db, file, str(problem))
        except Exception:
            _fail(
                db, file, "The import stopped because of an unexpected error. The file is stored unchanged."
            )
            raise


def _fail(db: Session, file: DataFile, message: str) -> None:
    db.rollback()
    file.status, file.error = "failed", message
    db.commit()


def request_deletion(db: Session, file: DataFile) -> DataFile:
    """Queue the deletion. Jobs of one column run in order, so it cannot meet an import or an analysis."""
    try:
        db.refresh(file, with_for_update=True)
    except InvalidRequestError as error:  # an earlier request deleted it
        raise not_found() from error
    if file.status in ("queued", "importing"):
        raise Refused(409, "file_pending", "Wait until this file is imported. Then delete it.")
    if file.status != "deleting" or file.error:
        file.status, file.error = "deleting", None
        file.job_id = enqueue(db, "delete_file", file.column_id, file_id=str(file.id))
        db.commit()
    return file


def delete_file(file_id: UUID) -> None:
    """Run by the worker. Removes the original and every value that came from it."""
    with new_session() as db:
        file = db.get(DataFile, file_id)
        if file is None:
            return
        try:
            if file.report:  # empty when the file was never imported
                _remove_content(db, file)
            db.delete(file)
            db.flush()
            # The commit comes last. If the worker stops before it, the job runs again and leaves no original.
            get_storage().delete(file.storage_key)
            db.commit()
        except Exception:
            db.rollback()
            file.error = DELETION_STOPPED
            db.commit()
            raise


def _remove_content(db: Session, file: DataFile) -> None:
    """What two files share is stored for one of them only, so the other files have to add it now."""
    if file.kind == "tag_list":
        db.execute(delete(TagInfo).where(TagInfo.column_id == file.column_id))
        for other in _other_files(db, file):
            with get_storage().local_copy(other.storage_key) as path:
                _import_tag_list(db, other, path)
    elif file.kind == "events":
        _remove_events(db, file)
    else:
        _remove_values(db, file)
        for other in _other_files(db, file):
            if other.report["values_already_present"]:
                other.status = "queued"
                other.job_id = enqueue(db, "import_file", other.column_id, file_id=str(other.id))


def _other_files(db: Session, file: DataFile) -> list[DataFile]:
    """Imported files of the same kind, oldest first. The lock keeps other requests from deleting them now."""
    others = (
        select(DataFile)
        .where(
            DataFile.column_id == file.column_id, DataFile.kind == file.kind, DataFile.status == "imported"
        )
        .order_by(DataFile.uploaded_at)
        .with_for_update()
    )
    return list(db.scalars(others))


def _remove_events(db: Session, file: DataFile) -> None:
    removed = db.execute(
        delete(PlantEvent)
        .where(PlantEvent.data_file_id == file.id)
        .returning(PlantEvent.type, PlantEvent.start, PlantEvent.end)
    )
    keys = {tuple(row) for row in removed}
    for other in _other_files(db, file):
        if other.report["values_already_present"]:
            with get_storage().local_copy(other.storage_key) as path:
                parsed = parse_events(path, other.column.timezone, other.date_order)
            # Any other event that is missing was removed or changed by an engineer, so it stays away.
            other.report = _store_events(db, other, parsed, only=keys)


def _remove_values(db: Session, file: DataFile) -> None:
    table = VALUE_TABLES[file.kind]
    tag_ids = db.scalars(select(Tag.id).where(Tag.column_id == file.column_id, Tag.source == file.kind)).all()
    # The tag ids let the database use its index. The file id alone would read the whole table.
    touched = db.scalars(
        text(
            f"WITH gone AS (DELETE FROM {table} WHERE tag_id = ANY(:tag_ids) AND data_file_id = :file_id "
            "RETURNING tag_id) SELECT DISTINCT tag_id FROM gone"
        ),
        {"tag_ids": tag_ids, "file_id": file.id},
    ).all()
    no_values = {"count": 0, "first": None, "last": None, "minimum": None, "maximum": None, "spark": []}
    db.execute(update(Tag).where(Tag.id.in_(touched)).values(no_values))
    _update_statistics(db, table, touched)
    is_mapped = select(TagMapping).where(TagMapping.tag_id == Tag.id).exists()
    db.execute(delete(Tag).where(Tag.id.in_(touched), Tag.count == 0, ~is_mapped))


def _import_historian(db: Session, file: DataFile, path: Path) -> dict:
    parsed = parse_historian(path, file.column.timezone, file.date_order)
    values = parsed.readings.assign(result_ts=pd.NaT)
    return _store_values(db, file, parsed.report, values, units=dict.fromkeys(parsed.report.tags, ""))


def _import_lab(db: Session, file: DataFile, path: Path) -> dict:
    parsed = parse_lab(path, file.column.timezone, file.date_order)
    names = {"test": "tag", "sample_time": "ts", "result_time": "result_ts"}
    values = parsed.results.rename(columns=names)
    units = values.groupby("tag")["unit"].first().to_dict()
    return _store_values(db, file, parsed.report, values, units)


def _import_events(db: Session, file: DataFile, path: Path) -> dict:
    parsed = parse_events(path, file.column.timezone, file.date_order)
    known = {grade["name"] for grade in file.column.grades}
    unknown = sorted({event.grade for event in parsed.events if event.type == "grade_change"} - known)
    if unknown:
        raise ImportProblem(f"This column does not have the grade {', '.join(unknown)}. Add the grade first.")
    return _store_events(db, file, parsed)


def _import_tag_list(db: Session, file: DataFile, path: Path) -> dict:
    parsed = parse_tag_list(path)
    add = insert(TagInfo.__table__)
    latest = {"description": add.excluded.description, "unit": add.excluded.unit}
    db.execute(
        add.on_conflict_do_update(index_elements=["column_id", "name"], set_=latest),
        [{"column_id": file.column_id, **asdict(row)} for row in parsed.rows],
    )
    return _report(parsed.report, len(parsed.rows), 0, 0)


_IMPORTS: dict[str, Callable[[Session, DataFile, Path], dict]] = {
    "historian": _import_historian,
    "lab": _import_lab,
    "events": _import_events,
    "tag_list": _import_tag_list,
}


def _report(report: ImportReport, imported: int, already_present: int, conflicting: int) -> dict:
    return vars(report) | {
        "values_imported": imported,
        "values_already_present": already_present,
        "conflicting_values": conflicting,
    }


def _key(event: Event | PlantEvent) -> tuple:
    """What makes an event unique in its column."""
    return event.type, event.start, event.end


def _store_events(db: Session, file: DataFile, parsed: EventsImport, only: set[tuple] | None = None) -> dict:
    """Add new events and return the report. With `only`, add no events except those with these keys."""
    rows = [
        {
            "id": uuid4(),
            "column_id": file.column_id,
            "type": event.type,
            "start_ts": event.start,
            "end_ts": event.end,
            "grade": event.grade if event.type == "grade_change" else None,
            "description": event.description,
            "source": "file",
            "data_file_id": file.id,
        }
        for event in parsed.events
        if only is None or _key(event) in only
    ]
    if rows:
        db.execute(insert(PlantEvent.__table__).on_conflict_do_nothing(), rows)
    stored = {_key(event): event for event in list_events(db, file.column)}
    added = sum(event.data_file_id == file.id for event in stored.values())
    conflicting = sum(
        event.type == "grade_change" and _key(event) in stored and stored[_key(event)].grade != event.grade
        for event in parsed.events
    )
    if conflicting:
        parsed.report.notes.append(
            f"Grade changes that are already stored with another grade: {conflicting:,}. "
            "The stored grade was kept. Edit the event to change it."
        )
    return _report(parsed.report, added, len(parsed.events) - added, conflicting)


def _store_values(
    db: Session, file: DataFile, report: ImportReport, values: pd.DataFrame, units: dict[str, str]
) -> dict:
    """Add new values and return the report.

    `values` has the columns tag, ts, result_ts, and value. `units` has the unit of every tag in the file.
    """
    table = VALUE_TABLES[file.kind]
    tag_ids = _ensure_tags(db, file, units)
    _copy_to_incoming(db, values, tag_ids)
    _drop_values_of_failed_files(db, file, table, list(tag_ids.values()))

    time = "timestamptz 'epoch' + {} * interval '1 microsecond'"
    # After another file was deleted, this file can meet its own values from its first import.
    own, present, conflicting = db.execute(
        text(
            f"""
            WITH known AS (
                DELETE FROM incoming USING {table} old
                WHERE old.tag_id = incoming.tag_id AND old.ts = {time.format("us")}
                    -- Without these limits, the database can choose to read the whole table.
                    AND old.tag_id = ANY(:tag_ids) AND old.ts BETWEEN :first AND :last
                RETURNING old.data_file_id = :file_id AS own, old.value <> incoming.value AS differs
            )
            SELECT count(*) FILTER (WHERE own), count(*) FILTER (WHERE NOT own),
                count(*) FILTER (WHERE differs) FROM known
            """
        ),
        {"tag_ids": list(tag_ids.values()), "first": report.start, "last": report.end, "file_id": file.id},
    ).one()
    extra_column, extra_value = (
        (", result_ts", f", {time.format('result_us')}") if table == "lab_result" else ("", "")
    )
    # Only new values are left. ON CONFLICT would look up each of them once more, and that is slow.
    added = db.execute(
        text(
            f"INSERT INTO {table} (tag_id, ts, value, data_file_id{extra_column}) "
            f"SELECT tag_id, {time.format('us')}, value, :file_id{extra_value} "
            f"FROM incoming ORDER BY tag_id, us"
        ),
        {"file_id": file.id},
    ).rowcount
    _update_statistics(db, table, list(tag_ids.values()))
    return _report(report, own + added, present, conflicting)


def _ensure_tags(db: Session, file: DataFile, units: dict[str, str]) -> dict[str, int]:
    """Return the id of each tag, and create the tags that are new.

    The tags stay locked until the import ends, so two imports cannot add the same value at the same time.
    """
    db.execute(
        insert(Tag.__table__).on_conflict_do_nothing(),
        [
            {"column_id": file.column_id, "source": file.kind, "name": name, "file_unit": unit}
            for name, unit in units.items()
        ],
    )
    tags = db.scalars(
        select(Tag)
        .where(Tag.column_id == file.column_id, Tag.source == file.kind, Tag.name.in_(units))
        .order_by(Tag.id)
        .with_for_update(key_share=True)
    ).all()
    for tag in tags:
        unit = units[tag.name]
        if tag.file_unit != unit and tag.count > 0:
            raise ImportProblem(
                f"{tag.name} uses {unit!r} here, but an earlier file uses {tag.file_unit!r}. "
                "Use the same unit in every file."
            )
        if tag.file_unit != unit:  # its earlier file was deleted
            tag.file_unit = unit
            ask_again(db, file.column, tag, file.uploaded_by_id)
    return {tag.name: tag.id for tag in tags}


def _copy_to_incoming(db: Session, values: pd.DataFrame, tag_ids: dict[str, int]) -> None:
    """Load the values into a temporary table."""
    db.execute(
        text(
            "CREATE TEMP TABLE incoming (tag_id int, us bigint, result_us bigint, value double precision) "
            "ON COMMIT DROP"
        )
    )
    cursor = db.connection().connection.driver_connection.cursor()
    with cursor.copy("COPY incoming FROM STDIN (FORMAT csv)") as copy:
        for start in range(0, len(values), 100_000):  # in parts, to use little memory
            part = values.iloc[start : start + 100_000]
            rows = pa.table(
                {
                    "tag_id": pa.array(part["tag"].map(tag_ids)),
                    # Whole microseconds load faster than time text and stay exact.
                    "us": _microseconds(part["ts"]),
                    "result_us": _microseconds(part["result_ts"]),
                    "value": pa.array(part["value"]),
                }
            )
            content = BytesIO()
            write_csv(rows, content, WriteOptions(include_header=False))
            copy.write(content.getvalue())


def _microseconds(times: pd.Series) -> pa.Array:
    return pa.array(pd.to_datetime(times, utc=True).dt.as_unit("us")).cast(pa.int64())


def _drop_values_of_failed_files(db: Session, file: DataFile, table: str, tag_ids: list[int]) -> None:
    """A file that fails when it is imported again keeps its first values, but no analysis uses them."""
    failed = db.scalars(
        select(DataFile.id).where(
            DataFile.column_id == file.column_id, DataFile.status == "failed", DataFile.report.is_not(None)
        )
    ).all()
    if failed:
        db.execute(
            text(f"DELETE FROM {table} WHERE tag_id = ANY(:tag_ids) AND data_file_id = ANY(:failed)"),
            {"tag_ids": tag_ids, "failed": failed},
        )


def _update_statistics(db: Session, table: str, tag_ids: list[int]) -> None:
    statement = text(
        f"""
        WITH ends AS (
            SELECT min(ts) AS first, max(ts) AS last FROM {table} WHERE tag_id = :tag_id
        ), buckets AS (
            SELECT least(60, 1 + floor(
                    60 * date_part('epoch', ts - first) / greatest(1, date_part('epoch', last - first))
                ))::int AS bucket,
                count(*) AS n, min(value) AS low, max(value) AS high, avg(value) AS mean
            FROM {table}, ends WHERE tag_id = :tag_id GROUP BY bucket
        ), total AS (
            SELECT sum(n) AS n, min(low) AS low, max(high) AS high, jsonb_agg(mean ORDER BY number) AS spark
            FROM generate_series(1, 60) AS number LEFT JOIN buckets ON bucket = number
        )
        UPDATE tag SET count = total.n, first = ends.first, last = ends.last,
            minimum = total.low, maximum = total.high, spark = total.spark
        FROM ends, total WHERE tag.id = :tag_id AND ends.first IS NOT NULL
        """
    )
    # For one tag, the database uses its index. For many tags, it can choose to read the whole table.
    for tag_id in tag_ids:
        db.execute(statement, {"tag_id": tag_id})
