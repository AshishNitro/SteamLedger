"""Login and access checks. Every route that takes an id gets its row from here."""

from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import Select, select
from sqlalchemy.orm import Session, joinedload

from app.db.models import (
    AnalysisRun,
    ColumnUnit,
    DataFile,
    DeviationRow,
    PlantEvent,
    RuleSetVersion,
    Site,
    SiteMember,
    User,
    UserSession,
    now,
)
from app.db.session import new_session
from app.errors import Refused, not_found
from app.security import digest

SESSION_COOKIE = "columnwise_session"


def open_db() -> Iterator[Session]:
    with new_session() as db:
        yield db


Db = Annotated[Session, Depends(open_db)]


def current_user(request: Request, db: Db) -> User:
    token = request.cookies.get(SESSION_COOKIE, "")
    session = db.get(UserSession, digest(token), options=[joinedload(UserSession.user)])
    if session is None or session.expires_at <= now():
        raise Refused(401, "login_required", "Log in to continue.")
    return session.user


CurrentUser = Annotated[User, Depends(current_user)]


def visible_sites(user: User) -> Select[tuple[UUID]]:
    return (
        select(Site.id)
        .join(SiteMember, SiteMember.site_id == Site.id)
        .where(SiteMember.user_id == user.id, Site.organization_id == user.organization_id)
    )


def _one_visible[Row](db: Session, user: User, query: Select[tuple[Row]]) -> Row:
    """Return the row when its column is in one of the user's sites."""
    row = db.scalar(query.where(ColumnUnit.site_id.in_(visible_sites(user))))
    if row is None:
        raise not_found()
    return row


def _site(site_id: UUID, db: Db, user: CurrentUser) -> Site:
    site = db.scalar(select(Site).where(Site.id == site_id, Site.id.in_(visible_sites(user))))
    if site is None:
        raise not_found()
    return site


def _column(column_id: UUID, db: Db, user: CurrentUser) -> ColumnUnit:
    return _one_visible(db, user, select(ColumnUnit).where(ColumnUnit.id == column_id))


def _file(file_id: UUID, db: Db, user: CurrentUser) -> DataFile:
    query = select(DataFile).join(ColumnUnit, ColumnUnit.id == DataFile.column_id)
    return _one_visible(db, user, query.where(DataFile.id == file_id))


def _event(event_id: UUID, db: Db, user: CurrentUser) -> PlantEvent:
    query = select(PlantEvent).join(ColumnUnit, ColumnUnit.id == PlantEvent.column_id)
    return _one_visible(db, user, query.where(PlantEvent.id == event_id))


def _rule_set(rule_set_id: UUID, db: Db, user: CurrentUser) -> RuleSetVersion:
    query = select(RuleSetVersion).join(ColumnUnit, ColumnUnit.id == RuleSetVersion.column_id)
    return _one_visible(db, user, query.where(RuleSetVersion.id == rule_set_id))


def _run(run_id: UUID, db: Db, user: CurrentUser) -> AnalysisRun:
    query = select(AnalysisRun).join(ColumnUnit, ColumnUnit.id == AnalysisRun.column_id)
    return _one_visible(db, user, query.where(AnalysisRun.id == run_id))


def _deviation(deviation_id: UUID, db: Db, user: CurrentUser) -> DeviationRow:
    query = select(DeviationRow).join(AnalysisRun).join(ColumnUnit, ColumnUnit.id == AnalysisRun.column_id)
    return _one_visible(db, user, query.where(DeviationRow.id == deviation_id))


OwnSite = Annotated[Site, Depends(_site)]
OwnColumn = Annotated[ColumnUnit, Depends(_column)]
OwnFile = Annotated[DataFile, Depends(_file)]
OwnEvent = Annotated[PlantEvent, Depends(_event)]
OwnRuleSet = Annotated[RuleSetVersion, Depends(_rule_set)]
OwnRun = Annotated[AnalysisRun, Depends(_run)]
OwnDeviation = Annotated[DeviationRow, Depends(_deviation)]
