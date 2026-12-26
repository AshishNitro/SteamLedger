"""Database tables.

Raw readings keep their original tag, value, and unit. Mapping and units apply when an analysis runs,
so a mapping change never edits history. A run stores everything it used and never changes after it ends.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Identity,
    Index,
    LargeBinary,
    MetaData,
    Text,
    UniqueConstraint,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, column_property, mapped_column, relationship


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {
        datetime: DateTime(timezone=True),
        str: Text,
        float: Double,
        dict[str, Any]: JSONB,
        list[Any]: JSONB,
        list[int]: ARRAY(BigInteger),
    }


def _uuid_key() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid7)


def _large() -> Mapped[Any]:
    """A part of a run that few screens need. The first use of one of these parts loads all of them."""
    return mapped_column(deferred=True, deferred_group="large")


def _one_of(column: str, *values: str) -> CheckConstraint:
    allowed = ", ".join(f"'{value}'" for value in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=f"{column}_known")


class Organization(Base):
    __tablename__ = "organization"
    id: Mapped[uuid.UUID] = _uuid_key()
    name: Mapped[str] = mapped_column(unique=True)


class User(Base):
    __tablename__ = "app_user"
    id: Mapped[uuid.UUID] = _uuid_key()
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organization.id", ondelete="CASCADE"), index=True
    )
    email: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    password_hash: Mapped[str]

    organization: Mapped[Organization] = relationship()


class UserSession(Base):
    __tablename__ = "user_session"
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(index=True)

    user: Mapped[User] = relationship()


class LoginFailure(Base):
    __tablename__ = "login_failure"
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    source: Mapped[bytes] = mapped_column(LargeBinary)  # hash of the address, with or without the email
    at: Mapped[datetime] = mapped_column(default=now)
    __table_args__ = (Index(None, "source", "at"),)


class Site(Base):
    __tablename__ = "site"
    id: Mapped[uuid.UUID] = _uuid_key()
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organization.id", ondelete="CASCADE"))
    name: Mapped[str]
    location: Mapped[str] = mapped_column(default="")

    columns: Mapped[list[ColumnUnit]] = relationship(back_populates="site", order_by="ColumnUnit.created_at")
    __table_args__ = (UniqueConstraint("organization_id", "name"),)


class SiteMember(Base):
    __tablename__ = "site_member"
    site_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("site.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class ColumnUnit(Base):
    __tablename__ = "column_unit"
    id: Mapped[uuid.UUID] = _uuid_key()
    site_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("site.id", ondelete="CASCADE"))
    name: Mapped[str]
    product: Mapped[str]
    timezone: Mapped[str]
    grades: Mapped[list[Any]]
    initial_grade: Mapped[str]
    lab_lag_minutes: Mapped[int] = mapped_column(default=0)
    steam_cost_per_t: Mapped[float | None]
    currency: Mapped[str | None]
    data_note: Mapped[str | None]
    is_simulated: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=now)

    site: Mapped[Site] = relationship(back_populates="columns")
    files: Mapped[list[DataFile]] = relationship(viewonly=True)
    __table_args__ = (
        UniqueConstraint("site_id", "name"),
        CheckConstraint("lab_lag_minutes >= 0", name="lag_not_negative"),
        CheckConstraint("steam_cost_per_t >= 0", name="cost_not_negative"),
    )


class DataFile(Base):
    __tablename__ = "data_file"
    id: Mapped[uuid.UUID] = _uuid_key()
    column_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("column_unit.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str]
    name: Mapped[str]
    storage_key: Mapped[str] = mapped_column(unique=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str]
    status: Mapped[str] = mapped_column(default="queued")
    error: Mapped[str | None]
    date_order: Mapped[str]
    uploaded_at: Mapped[datetime] = mapped_column(default=now)
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    report: Mapped[dict[str, Any] | None]
    job_id: Mapped[int | None] = mapped_column(BigInteger)

    column: Mapped[ColumnUnit] = relationship()
    uploaded_by: Mapped[User] = relationship()
    __table_args__ = (
        _one_of("kind", "historian", "lab", "events", "tag_list"),
        _one_of("status", "queued", "importing", "imported", "failed", "deleting"),
        # A failed or deleted file can be uploaded again. Any other repeat returns the existing file.
        Index(
            "uq_data_file_content",
            "column_id",
            "kind",
            "sha256",
            unique=True,
            postgresql_where=text("status NOT IN ('failed', 'deleting')"),
        ),
    )


class Tag(Base):
    """A sensor signal or a laboratory test. The statistics are updated after each import."""

    __tablename__ = "tag"
    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    column_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("column_unit.id", ondelete="CASCADE"))
    source: Mapped[str]
    name: Mapped[str]
    file_unit: Mapped[str] = mapped_column(default="")
    count: Mapped[int] = mapped_column(BigInteger, default=0)
    first: Mapped[datetime | None]
    last: Mapped[datetime | None]
    minimum: Mapped[float | None]
    maximum: Mapped[float | None]
    spark: Mapped[list[Any]] = mapped_column(default=list)
    __table_args__ = (_one_of("source", "historian", "lab"), UniqueConstraint("column_id", "source", "name"))


class TagInfo(Base):
    """A row of the plant's own tag list. The list can arrive before or after the readings."""

    __tablename__ = "tag_info"
    column_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("column_unit.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str] = mapped_column(primary_key=True)
    description: Mapped[str]
    unit: Mapped[str]


class Reading(Base):
    __tablename__ = "reading"
    tag_id: Mapped[int] = mapped_column(ForeignKey("tag.id", ondelete="CASCADE"), primary_key=True)
    ts: Mapped[datetime] = mapped_column(primary_key=True)
    value: Mapped[float]
    data_file_id: Mapped[uuid.UUID]  # no foreign key: checking it for each row doubles the import time


class LabResult(Base):
    __tablename__ = "lab_result"
    tag_id: Mapped[int] = mapped_column(ForeignKey("tag.id", ondelete="CASCADE"), primary_key=True)
    ts: Mapped[datetime] = mapped_column(primary_key=True)  # sample time, not result time
    result_ts: Mapped[datetime | None]
    value: Mapped[float]
    data_file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_file.id", ondelete="CASCADE"))


class Mapping(Base):
    __tablename__ = "mapping"
    id: Mapped[uuid.UUID] = _uuid_key()
    column_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("column_unit.id", ondelete="CASCADE"))
    version: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=now)
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))

    created_by: Mapped[User] = relationship()
    items: Mapped[list[TagMapping]] = relationship(cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("column_id", "version"),)


class TagMapping(Base):
    __tablename__ = "tag_mapping"
    mapping_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mapping.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[int] = mapped_column(ForeignKey("tag.id", ondelete="CASCADE"), primary_key=True)
    meaning: Mapped[str]
    unit: Mapped[str]

    tag: Mapped[Tag] = relationship()
    __table_args__ = (UniqueConstraint("mapping_id", "meaning"),)


class PlantEvent(Base):
    __tablename__ = "event"
    id: Mapped[uuid.UUID] = _uuid_key()
    column_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("column_unit.id", ondelete="CASCADE"))
    type: Mapped[str]
    start: Mapped[datetime] = mapped_column("start_ts")
    end: Mapped[datetime] = mapped_column("end_ts")
    grade: Mapped[str | None]
    description: Mapped[str] = mapped_column(default="")
    source: Mapped[str]
    data_file_id: Mapped[uuid.UUID | None] = mapped_column(  # empty after an engineer changed the event
        ForeignKey("data_file.id", ondelete="CASCADE"), index=True
    )
    __table_args__ = (
        _one_of("type", "shutdown", "grade_change", "calibration", "quality_override", "maintenance"),
        _one_of("source", "file", "manual"),
        CheckConstraint("end_ts > start_ts", name="end_after_start"),
        CheckConstraint("type <> 'grade_change' OR grade IS NOT NULL", name="grade_change_has_grade"),
        UniqueConstraint("column_id", "type", "start_ts", "end_ts"),
    )


class RuleSetVersion(Base):
    __tablename__ = "rule_set"
    id: Mapped[uuid.UUID] = _uuid_key()
    column_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("column_unit.id", ondelete="CASCADE"))
    version: Mapped[int]
    values: Mapped[dict[str, Any]]
    note: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(default=now)
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    approved_at: Mapped[datetime | None]
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app_user.id"))

    created_by: Mapped[User] = relationship(foreign_keys=[created_by_id])
    approved_by: Mapped[User | None] = relationship(foreign_keys=[approved_by_id])
    __table_args__ = (UniqueConstraint("column_id", "version"),)


class AnalysisRun(Base):
    __tablename__ = "analysis_run"
    id: Mapped[uuid.UUID] = _uuid_key()
    column_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("column_unit.id", ondelete="CASCADE"))
    kind: Mapped[str]
    status: Mapped[str] = mapped_column(default="queued")
    error: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(default=now)
    finished_at: Mapped[datetime | None]
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    job_id: Mapped[int | None] = mapped_column(BigInteger)

    # Copies of everything the run used, so later edits do not change an old result.
    engine_version: Mapped[str]
    mapping_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mapping.id"))
    rule_set_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rule_set.id"))
    rules_approved: Mapped[bool]
    files: Mapped[list[Any]]
    events: Mapped[list[Any]] = _large()
    accepted: Mapped[list[Any]] = _large()
    settings: Mapped[dict[str, Any]]

    summary: Mapped[dict[str, Any] | None]
    tag_health: Mapped[list[Any] | None] = _large()
    balance: Mapped[list[Any] | None] = _large()
    exclusions: Mapped[list[Any] | None] = _large()

    column: Mapped[ColumnUnit] = relationship()
    created_by: Mapped[User] = relationship()
    mapping: Mapped[Mapping] = relationship()
    rule_set: Mapped[RuleSetVersion] = relationship()
    __table_args__ = (
        _one_of("kind", "full", "quality"),
        _one_of("status", "queued", "running", "done", "failed"),
        Index(None, "column_id", "created_at"),
        Index(
            "uq_analysis_run_active",
            "column_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )


class QualityIssueRow(Base):
    __tablename__ = "quality_issue"
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("analysis_run.id", ondelete="CASCADE"))
    kind: Mapped[str]
    meaning: Mapped[str | None]
    tag: Mapped[str | None]
    start: Mapped[datetime] = mapped_column("start_ts")
    end: Mapped[datetime] = mapped_column("end_ts")
    count: Mapped[int]
    message: Mapped[str]
    __table_args__ = (Index(None, "run_id", "start_ts"),)


class DeviationRow(Base):
    __tablename__ = "deviation"
    id: Mapped[uuid.UUID] = _uuid_key()
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("analysis_run.id", ondelete="CASCADE"))
    index: Mapped[int]
    kind: Mapped[str]
    level: Mapped[str]
    level_reason: Mapped[str]
    basis: Mapped[str]
    start: Mapped[datetime] = mapped_column("start_ts")
    end: Mapped[datetime] = mapped_column("end_ts")
    grade: Mapped[str]
    comparables: Mapped[list[int]]
    hours: Mapped[float]
    specific_steam: Mapped[float]
    expected: Mapped[float]
    expected_low: Mapped[float]
    expected_high: Mapped[float]
    excess_pct: Mapped[float]
    excess_steam_t: Mapped[float]
    excess_steam_low_t: Mapped[float]
    excess_steam_high_t: Mapped[float]
    estimated_value: Mapped[float | None]
    off_spec_share: Mapped[float]
    purity: Mapped[float]
    purity_limit: Mapped[float]
    purity_sampled_at: Mapped[datetime]
    conditions: Mapped[list[Any]]
    signals: Mapped[list[Any]]
    checks: Mapped[list[Any]]

    run: Mapped[AnalysisRun] = relationship()
    reviews: Mapped[list[Review]] = relationship(order_by="Review.id")
    __table_args__ = (
        UniqueConstraint("run_id", "index"),
        _one_of("kind", "high_steam", "off_spec_steam"),
        _one_of("level", "investigate", "watch"),
        _one_of("basis", "product", "feed"),
    )

    @property
    def review(self) -> Review | None:
        """The latest conclusion. Earlier ones stay in the table as history."""
        return self.reviews[-1] if self.reviews else None


class OperatingPeriod(Base):
    __tablename__ = "operating_period"
    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analysis_run.id", ondelete="CASCADE"), primary_key=True
    )
    index: Mapped[int] = mapped_column(primary_key=True)
    start: Mapped[datetime] = mapped_column("start_ts")
    end: Mapped[datetime] = mapped_column("end_ts")
    status: Mapped[str]
    reason: Mapped[str | None]
    grade: Mapped[str | None]
    basis: Mapped[str]
    metrics: Mapped[dict[str, Any]]
    purity_sampled_at: Mapped[datetime | None]
    off_spec_share: Mapped[float | None]
    expected: Mapped[float | None]
    expected_low: Mapped[float | None]
    expected_high: Mapped[float | None]
    comparables: Mapped[list[int]]
    deviation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("deviation.id", ondelete="CASCADE"), index=True
    )
    __table_args__ = (_one_of("basis", "product", "feed"),)


DeviationRow.period_count = column_property(
    select(func.count())
    .where(OperatingPeriod.deviation_id == DeviationRow.id)
    .correlate(DeviationRow)
    .scalar_subquery()
)


class Review(Base):
    __tablename__ = "review"
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    deviation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("deviation.id", ondelete="CASCADE"), index=True
    )
    conclusion: Mapped[str]
    comment: Mapped[str] = mapped_column(default="")
    minutes_spent: Mapped[int | None]
    reviewed_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    reviewed_at: Mapped[datetime] = mapped_column(default=now)
    carried_over: Mapped[bool] = mapped_column(default=False)

    reviewed_by: Mapped[User] = relationship()
    __table_args__ = (_one_of("conclusion", "useful", "known", "false", "unclear"),)
