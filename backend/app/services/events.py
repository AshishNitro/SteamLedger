from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.schemas import EventIn
from app.db.models import ColumnUnit, PlantEvent
from app.errors import Refused

from .times import local_to_utc


def list_events(db: Session, column: ColumnUnit) -> list[PlantEvent]:
    return list(
        db.scalars(select(PlantEvent).where(PlantEvent.column_id == column.id).order_by(PlantEvent.start))
    )


def create_event(db: Session, column: ColumnUnit, body: EventIn) -> PlantEvent:
    event = PlantEvent(column_id=column.id, source="manual")
    db.add(event)
    return _fill(db, event, column, body)


def update_event(db: Session, event: PlantEvent, body: EventIn) -> PlantEvent:
    event.data_file_id = None  # Work by hand stays when someone deletes the file.
    return _fill(db, event, db.get(ColumnUnit, event.column_id), body)


def _fill(db: Session, event: PlantEvent, column: ColumnUnit, body: EventIn) -> PlantEvent:
    # Around a clock change, an event covers all the time that it could mean.
    start = local_to_utc(body.start_local, column.timezone, later=False)
    end = local_to_utc(body.end_local, column.timezone, later=True)
    if end <= start:
        raise Refused(422, "invalid_time", "The end must be after the start.")
    if body.type == "grade_change" and body.grade not in {grade["name"] for grade in column.grades}:
        raise Refused(422, "unknown_grade", "Choose the new grade from the grades of this column.")
    event.type, event.start, event.end, event.description = body.type, start, end, body.description
    event.grade = body.grade if body.type == "grade_change" else None
    try:
        db.commit()
    except IntegrityError as error:
        raise Refused(
            409, "event_exists", "An event of this type with the same times already exists."
        ) from error
    return event
