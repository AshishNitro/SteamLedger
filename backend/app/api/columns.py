"""Sites, columns, and their setup: files, tags, events, and rules."""

from typing import Annotated

from fastapi import APIRouter, Form, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.models import Site
from app.importer.types import DateOrder
from app.services import columns, events, files, rules, tags
from app.storage import get_storage

from .deps import CurrentUser, Db, OwnColumn, OwnEvent, OwnFile, OwnRuleSet, OwnSite, visible_sites
from .schemas import (
    ColumnIn,
    ColumnOut,
    ColumnPatch,
    EventIn,
    EventOut,
    FileKind,
    FileOut,
    MappingIn,
    RuleSetIn,
    RulesOut,
    SiteIn,
    SiteOut,
    TagsOut,
)
from .views import file_out, rules_out

router = APIRouter()


@router.get("/sites")
def list_sites(db: Db, user: CurrentUser) -> list[SiteOut]:
    visible = select(Site).where(Site.id.in_(visible_sites(user))).order_by(Site.name)
    sites = db.scalars(visible.options(selectinload(Site.columns))).all()
    summaries = columns.summarize(db, [column for site in sites for column in site.columns])
    return [SiteOut.of(site, columns=[summaries[column.id] for column in site.columns]) for site in sites]


@router.post("/sites", status_code=201)
def create_site(body: SiteIn, db: Db, user: CurrentUser) -> SiteOut:
    return SiteOut.of(columns.create_site(db, user, body), columns=[])


@router.delete("/sites/{site_id}", status_code=204)
def delete_site(site: OwnSite, db: Db) -> None:
    columns.delete_site(db, site)


@router.post("/sites/{site_id}/columns", status_code=201)
def create_column(site: OwnSite, body: ColumnIn, db: Db, user: CurrentUser) -> ColumnOut:
    return columns.describe(db, columns.create_column(db, site, user, body))


@router.get("/columns/{column_id}")
def get_column(column: OwnColumn, db: Db) -> ColumnOut:
    return columns.describe(db, column)


@router.patch("/columns/{column_id}")
def update_column(column: OwnColumn, body: ColumnPatch, db: Db) -> ColumnOut:
    return columns.describe(db, columns.update_column(db, column, body))


@router.delete("/columns/{column_id}", status_code=204)
def delete_column(column: OwnColumn, db: Db) -> None:
    columns.delete_column(db, column)


@router.get("/columns/{column_id}/files")
def list_files(column: OwnColumn, db: Db) -> list[FileOut]:
    return [file_out(file) for file in files.list_files(db, column)]


@router.post("/columns/{column_id}/files", status_code=202)
def upload_file(
    column: OwnColumn,
    kind: Annotated[FileKind, Form()],
    file: UploadFile,
    db: Db,
    user: CurrentUser,
    date_order: Annotated[DateOrder, Form()] = "auto",
) -> FileOut:
    stored, already_uploaded = files.receive(
        db, column, user, kind, date_order, file.filename or "", file.file
    )
    return file_out(stored, already_uploaded)


@router.delete("/files/{file_id}", status_code=202)
def delete_file(file: OwnFile, db: Db) -> FileOut:
    return file_out(files.request_deletion(db, file))


@router.get("/files/{file_id}/original")
def download_original(file: OwnFile):
    with get_storage().local_copy(file.storage_key) as path:
        return FileResponse(
            path,
            media_type="application/octet-stream",
            filename=file.name,
            headers={"X-Content-Type-Options": "nosniff"},
        )


@router.get("/columns/{column_id}/tags")
def list_tags(column: OwnColumn, db: Db) -> TagsOut:
    return tags.list_tags(db, column)


@router.put("/columns/{column_id}/mapping")
def save_mapping(column: OwnColumn, body: MappingIn, db: Db, user: CurrentUser) -> TagsOut:
    tags.save_mapping(db, column, user, body)
    return tags.list_tags(db, column)


@router.get("/columns/{column_id}/events")
def list_events(column: OwnColumn, db: Db) -> list[EventOut]:
    return events.list_events(db, column)


@router.post("/columns/{column_id}/events", status_code=201)
def create_event(column: OwnColumn, body: EventIn, db: Db) -> EventOut:
    return events.create_event(db, column, body)


@router.put("/events/{event_id}")
def update_event(event: OwnEvent, body: EventIn, db: Db) -> EventOut:
    return events.update_event(db, event, body)


@router.delete("/events/{event_id}", status_code=204)
def delete_event(event: OwnEvent, db: Db) -> None:
    db.delete(event)
    db.commit()


@router.get("/columns/{column_id}/rules")
def get_rules(column: OwnColumn, db: Db) -> RulesOut:
    return rules_out(db, column)


@router.post("/columns/{column_id}/rules", status_code=201)
def create_rules(column: OwnColumn, body: RuleSetIn, db: Db, user: CurrentUser) -> RulesOut:
    rules.create_rules(db, column, user, body)
    return rules_out(db, column)


@router.post("/rules/{rule_set_id}/approve")
def approve_rules(rule_set: OwnRuleSet, db: Db, user: CurrentUser) -> RulesOut:
    return rules_out(db, rules.approve_rules(db, rule_set, user))
