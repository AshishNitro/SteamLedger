"""API contract. The frontend generates its TypeScript types from these models.

All times in responses are UTC. The client shows them in the column's time zone.
Mass flows are t/h, masses are t, and specific steam is t steam per t product.
"""

from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.engine.meanings import Group, Source
from app.engine.types import Basis, DeviationKind, Direction, EventType, IssueKind, Level, PeriodStatus
from app.importer.types import DateOrder

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
FileKind = Literal["historian", "lab", "events", "tag_list"]
FileStatus = Literal["queued", "importing", "imported", "failed", "deleting"]
RunKind = Literal["full", "quality"]
RunStatus = Literal["queued", "running", "done", "failed"]
Conclusion = Literal["useful", "known", "false", "unclear"]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    @classmethod
    def of(cls, row: object, **others: Any) -> Self:
        """Copy the fields that the row has under the same name. Pass all other fields."""
        same = {name: getattr(row, name) for name in cls.model_fields if name not in others}
        return cls(**same, **others)


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ErrorOut(Out):
    code: str
    message: str
    details: list[str] = []


class LoginIn(In):
    email: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254)]
    password: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class UserOut(Out):
    id: UUID
    email: str
    name: str
    organization: str


class MeaningOut(Out):
    id: str
    label: str
    group: Group
    source: Source
    required: bool
    unit: str
    units: list[str]
    help: str


class EventTypeOut(Out):
    id: EventType
    label: str
    excluded: bool
    help: str


class MetaOut(Out):
    app_name: str
    demo_login: LoginIn | None = Field(description="Set only when the server runs in demo mode.")
    meanings: list[MeaningOut]
    event_types: list[EventTypeOut]
    timezones: list[str]
    max_upload_mb: int


class Grade(In):
    name: Name
    min_purity: Annotated[float, Field(gt=0, le=100, description="wt%")]


Grades = Annotated[list[Grade], Field(min_length=1, max_length=20)]
LabLag = Annotated[int, Field(ge=0, le=1440)]
SteamCost = Annotated[float, Field(ge=0, le=10000)]
Currency = Annotated[str, StringConstraints(pattern="^[A-Z]{3}$")]


class ColumnIn(In):
    name: Name
    product: Name
    timezone: str = Field(description="IANA name, for example Europe/Berlin. Fixed after creation.")
    grades: Grades
    initial_grade: Name
    lab_lag_minutes: LabLag = 0
    steam_cost_per_t: SteamCost | None = None
    currency: Currency | None = None


class ColumnPatch(In):
    name: Name | None = None
    product: Name | None = None
    grades: Grades | None = None
    initial_grade: Name | None = None
    lab_lag_minutes: LabLag | None = None
    steam_cost_per_t: SteamCost | None = None
    currency: Currency | None = None


class SetupOut(Out):
    files_imported: int
    files_pending: int
    files_failed: int
    tags_found: int
    tags_mapped: int
    mapping_version: int | None
    missing_required: list[str] = Field(description="Meaning ids that still need a tag.")
    events: int
    can_analyze: bool
    can_check_quality: bool


class ColumnSummaryOut(Out):
    id: UUID
    name: str
    product: str
    data_note: str | None = Field(description="For example 'Simulated data'. Show it on every screen.")
    data_start: datetime | None
    data_end: datetime | None
    timezone: str
    setup: SetupOut
    latest_run_id: UUID | None = Field(description="Latest finished full analysis.")
    latest_run_at: datetime | None
    deviations: int | None
    watch_items: int | None
    off_spec_warnings: int | None
    open_deviations: int | None = Field(description="Deviations without a conclusion.")
    excess_steam_t: float | None
    usable_share: float | None = Field(description="0 to 1. Share of operating time that supports a result.")


class ColumnOut(ColumnSummaryOut):
    site_id: UUID
    site_name: str
    grades: list[Grade]
    initial_grade: str
    lab_lag_minutes: int
    steam_cost_per_t: float | None
    currency: str | None
    active_run_id: UUID | None = Field(description="Run that is queued or running now.")


class SiteIn(In):
    name: Name
    location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""


class SiteOut(Out):
    id: UUID
    name: str
    location: str
    columns: list[ColumnSummaryOut]


class ImportReportOut(Out):
    rows_read: int
    values_imported: int
    values_already_present: int
    conflicting_values: int = Field(
        description="Same tag and time, different value. The first value is kept."
    )
    duplicate_rows: int
    not_numeric: int = Field(description="Text such as 'Bad'. It becomes a gap.")
    rejected_times: int = Field(description="Rows with an unreadable or impossible time.")
    interval_seconds: float | None
    start: datetime | None
    end: datetime | None
    tags: list[str]
    notes: list[str]


class FileOut(Out):
    id: UUID
    kind: FileKind
    name: str
    size_bytes: int
    sha256: str
    status: FileStatus
    error: str | None
    date_order: DateOrder
    uploaded_at: datetime
    uploaded_by: str
    report: ImportReportOut | None
    already_uploaded: bool = Field(
        default=False, description="True when this exact file exists. Nothing was added."
    )


class SuggestionOut(Out):
    meaning: str
    unit: str | None
    reason: str


class TagOut(Out):
    id: int
    name: str
    source: Source
    description: str
    file_unit: str = Field(description="Unit text from the plant's tag list or laboratory file.")
    known_units: list[str] = Field(
        description="The app's units that `file_unit` can mean. Two when it does not say gauge or absolute."
    )
    count: int
    first: datetime | None
    last: datetime | None
    minimum: float | None
    maximum: float | None
    spark: list[float | None] = Field(description="Up to 60 evenly spaced averages, in the file's unit.")
    meaning: str | None
    unit: str | None
    suggestion: SuggestionOut | None


class TagsOut(Out):
    tags: list[TagOut]
    mapping_version: int | None
    confirmed_at: datetime | None
    confirmed_by: str | None


class MappingItem(In):
    tag_id: int
    meaning: str
    unit: str


class MappingIn(In):
    items: Annotated[list[MappingItem], Field(max_length=100)]
    base_version: int | None = Field(
        default=None,
        description="Mapping version that this edit started from. Leave it out for the first mapping.",
    )


class EventIn(In):
    type: EventType
    start_local: datetime = Field(
        description="Plant local time without an offset, for example 2026-08-01T10:00."
    )
    end_local: datetime
    grade: Name | None = Field(default=None, description="New grade. Required for a grade change.")
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


class EventOut(Out):
    id: UUID
    type: EventType
    start: datetime
    end: datetime
    grade: str | None
    description: str
    source: Literal["file", "manual"]


class RuleFieldOut(Out):
    id: str
    label: str
    group: str
    unit: str
    help: str
    minimum: float
    maximum: float
    step: float


class RuleSetOut(Out):
    id: UUID
    version: int
    values: dict[str, float]
    note: str
    created_at: datetime
    created_by: str
    approved_at: datetime | None
    approved_by: str | None


class RulesOut(Out):
    fields: list[RuleFieldOut]
    current: RuleSetOut
    history: list[RuleSetOut]


class RuleSetIn(In):
    values: dict[str, float]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


class RunIn(In):
    kind: RunKind = "full"


class RunFileOut(Out):
    id: UUID
    name: str
    sha256: str
    deleted: bool = Field(description="True when someone deleted this file after the analysis.")


class TimeShareOut(Out):
    id: str
    label: str
    hours: float
    usable: bool


class RunSummaryOut(Out):
    data_start: datetime
    data_end: datetime
    operating_hours: float
    usable_share: float
    time_shares: list[TimeShareOut] = Field(
        description="All hours, split by result or by reason for exclusion."
    )
    period_counts: dict[PeriodStatus, int]
    deviations: int = Field(description="Deviations at the level 'investigate', of both kinds.")
    watch_items: int
    off_spec_warnings: int = Field(description="Deviations of the kind 'off_spec_steam', at any level.")
    excess_steam_t: float = Field(description="Sum over the level 'investigate'.")
    estimated_value: float | None
    currency: str | None
    range_coverage: float | None = Field(
        description="Share of compared periods inside the range, outside deviations."
    )
    baseline_error_pct: float | None = Field(description="Median absolute error on later normal periods.")
    limits: list[str] = Field(description="Plain sentences on what limits this result. Always show them.")


class RunOut(Out):
    id: UUID
    column_id: UUID
    kind: RunKind
    status: RunStatus
    error: str | None
    created_at: datetime
    finished_at: datetime | None
    created_by: str
    engine_version: str
    mapping_version: int
    rules_version: int
    rules_approved: bool
    files: list[RunFileOut]
    summary: RunSummaryOut | None


class ListedRunOut(RunOut):
    events_changed: bool = Field(description="The events are not the ones that this run used.")
    settings_changed: bool = Field(description="The column settings are not the ones that this run used.")


class ExclusionOut(Out):
    start: datetime
    end: datetime
    reason: str
    label: str


class QualityIssueOut(Out):
    kind: IssueKind
    tag: str | None
    meaning: str | None
    start: datetime
    end: datetime
    count: int
    message: str


class TagHealthOut(Out):
    tag: str
    meaning: str
    label: str
    unit: str
    good_share: float
    gap_hours: float
    stuck_hours: float
    impossible_count: int


class BalancePointOut(Out):
    start: datetime
    end: datetime
    error_pct: float = Field(description="(feed - distillate - bottoms) / feed, in percent.")
    ok: bool


class QualityOut(Out):
    run: RunOut
    tags: list[TagHealthOut]
    issues: list[QualityIssueOut]
    balance: list[BalancePointOut]
    balance_limit_pct: float
    exclusions: list[ExclusionOut]


class PeriodOut(Out):
    id: int
    start: datetime
    end: datetime
    status: PeriodStatus
    reason: str | None = Field(description="Why there is no result, for insufficient and excluded periods.")
    grade: str | None
    basis: Basis = Field(
        description="What specific steam is divided by. 'feed' is used while the product is off-spec. "
        "Never draw both on one axis."
    )
    specific_steam: float | None
    expected: float | None
    expected_low: float | None
    expected_high: float | None
    comparable_count: int
    steam_flow: float | None
    feed_flow: float | None
    column_pressure: float | None
    feed_composition: float | None
    purity: float | None
    purity_sampled_at: datetime | None = Field(description="Sample time of the newest result used here.")
    off_spec_share: float | None = Field(description="0 to 1. Share of the product that was off-spec.")
    deviation_id: UUID | None


class PeriodsOut(Out):
    run_id: UUID
    periods: list[PeriodOut]


class SignalOut(Out):
    meaning: str
    label: str
    unit: str
    actual: float
    comparable_median: float
    comparable_low: float
    comparable_high: float
    direction: Direction
    text: str


class ReviewIn(In):
    conclusion: Conclusion
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""
    minutes_spent: Annotated[int, Field(ge=0, le=10000)] | None = None


class ReviewOut(Out):
    conclusion: Conclusion
    comment: str
    minutes_spent: int | None
    reviewed_by: str
    reviewed_at: datetime
    carried_over: bool = Field(
        description="True when the conclusion comes from the same case in an earlier run."
    )


class DeviationOut(Out):
    id: UUID
    run_id: UUID
    kind: DeviationKind
    level: Level
    level_reason: str = Field(description="Plain sentence: why this level.")
    basis: Basis
    off_spec_share: float
    purity: float | None
    purity_limit: float
    purity_sampled_at: datetime | None
    checks: list[str] = Field(description="What to check next. Suggestions, not a diagnosis.")
    start: datetime
    end: datetime
    hours: float
    period_count: int
    grade: str
    specific_steam: float
    expected: float
    expected_low: float
    expected_high: float
    excess_pct: float
    excess_steam_t: float
    excess_steam_low_t: float
    excess_steam_high_t: float
    estimated_value: float | None
    currency: str | None
    comparable_count: int
    signals: list[SignalOut] = Field(description="Evidence that is not used for matching. Strongest first.")
    review: ReviewOut | None


class DeviationDetailOut(DeviationOut):
    run: RunOut
    column: ColumnOut
    conditions: list[SignalOut] = Field(description="Values used for matching, plus product purity.")
    periods: list[PeriodOut]
    comparables: list[PeriodOut]
    previous_id: UUID | None
    next_id: UUID | None


class TrendSeriesOut(Out):
    meaning: str
    label: str
    unit: str
    tag: str
    style: Literal["line", "points"]
    points: list[tuple[int, float | None]] = Field(
        description="UTC milliseconds and value. A null value marks a gap: never draw a line across it."
    )


class ExpectedBandOut(Out):
    start: datetime
    end: datetime
    low: float
    middle: float
    high: float


class TrendsOut(Out):
    start: datetime
    end: datetime
    timezone: str
    series: list[TrendSeriesOut]
    expected_steam: list[ExpectedBandOut] = Field(description="Expected steam flow in t/h, per period.")
    exclusions: list[ExclusionOut]
    issues: list[QualityIssueOut]
    events: list[EventOut]
