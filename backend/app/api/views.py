"""Turn database rows into the shapes of the API contract."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AnalysisRun,
    ColumnUnit,
    DataFile,
    DeviationRow,
    OperatingPeriod,
    QualityIssueRow,
    Review,
    RuleSetVersion,
    User,
)
from app.engine.meanings import MEANINGS
from app.services.columns import describe
from app.services.deviations import ranked_ids
from app.services.periods import comparable_periods, list_periods
from app.services.rules import rule_fields, rule_versions
from app.services.runs import files_of_run, list_runs, runs_with_other_events, settings_now

from .schemas import (
    DeviationDetailOut,
    DeviationOut,
    FileOut,
    ListedRunOut,
    QualityIssueOut,
    QualityOut,
    ReviewOut,
    RuleSetOut,
    RulesOut,
    RunOut,
    UserOut,
)


def user_out(user: User) -> UserOut:
    return UserOut.of(user, organization=user.organization.name)


def file_out(file: DataFile, already_uploaded: bool = False) -> FileOut:
    return FileOut.of(file, uploaded_by=file.uploaded_by.name, already_uploaded=already_uploaded)


def rules_out(db: Session, column: ColumnUnit) -> RulesOut:
    history = [_rule_set_out(version) for version in rule_versions(db, column)]
    return RulesOut(fields=rule_fields(), current=history[0], history=history)


def _rule_set_out(version: RuleSetVersion) -> RuleSetOut:
    return RuleSetOut.of(
        version,
        created_by=version.created_by.name,
        approved_by=version.approved_by and version.approved_by.name,
    )


def run_out(run: AnalysisRun) -> RunOut:
    return RunOut.of(
        run,
        created_by=run.created_by.name,
        mapping_version=run.mapping.version,
        rules_version=run.rule_set.version,
        files=files_of_run(run),
    )


def run_list_out(db: Session, column: ColumnUnit) -> list[ListedRunOut]:
    other_events = runs_with_other_events(db, column)
    return [
        ListedRunOut(
            **run_out(run).model_dump(),
            events_changed=run.id in other_events,
            settings_changed=run.settings != settings_now(column),
        )
        for run in list_runs(db, column)
    ]


def quality_out(db: Session, run: AnalysisRun) -> QualityOut:
    issues = select(QualityIssueRow).where(QualityIssueRow.run_id == run.id).order_by(QualityIssueRow.start)
    return QualityOut(
        run=run_out(run),
        tags=[
            health | {"label": MEANINGS[health["meaning"]].label, "unit": MEANINGS[health["meaning"]].unit}
            for health in run.tag_health
        ],
        issues=[QualityIssueOut.model_validate(issue) for issue in db.scalars(issues)],
        balance=run.balance,
        balance_limit_pct=run.rule_set.values["max_balance_error_pct"],
        exclusions=run.exclusions,
    )


def _review_out(review: Review) -> ReviewOut:
    return ReviewOut.of(review, reviewed_by=review.reviewed_by.name)


def deviation_out(deviation: DeviationRow) -> DeviationOut:
    return DeviationOut.of(
        deviation,
        comparable_count=len(deviation.comparables),
        currency=deviation.run.settings["currency"],
        review=deviation.review and _review_out(deviation.review),
    )


def deviation_detail_out(db: Session, deviation: DeviationRow) -> DeviationDetailOut:
    order = ranked_ids(db, deviation.run)
    place = order.index(deviation.id)
    return DeviationDetailOut(
        **deviation_out(deviation).model_dump(),
        run=run_out(deviation.run),
        column=describe(db, deviation.run.column),
        conditions=deviation.conditions,
        periods=list_periods(db, deviation.run_id, OperatingPeriod.deviation_id == deviation.id),
        comparables=comparable_periods(db, deviation),
        previous_id=order[place - 1] if place > 0 else None,
        next_id=order[place + 1] if place + 1 < len(order) else None,
    )
