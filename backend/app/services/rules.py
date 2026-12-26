from functools import cache

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.schemas import RuleFieldOut, RuleSetIn
from app.db.models import ColumnUnit, RuleSetVersion, User, now
from app.engine.rules import RuleSet
from app.errors import Refused


def rule_versions(db: Session, column: ColumnUnit) -> list[RuleSetVersion]:
    """Newest first."""
    return list(
        db.scalars(
            select(RuleSetVersion)
            .where(RuleSetVersion.column_id == column.id)
            .order_by(RuleSetVersion.version.desc())
            .options(joinedload(RuleSetVersion.created_by), joinedload(RuleSetVersion.approved_by))
        )
    )


def default_rules(column: ColumnUnit, user: User) -> RuleSetVersion:
    return RuleSetVersion(
        column_id=column.id,
        version=1,
        values=RuleSet().model_dump(),
        note="Default values. They are a starting point.",
        created_by_id=user.id,
    )


def create_rules(db: Session, column: ColumnUnit, user: User, body: RuleSetIn) -> None:
    current = rule_versions(db, column)[0]
    try:
        values = RuleSet(**(current.values | body.values)).model_dump()
    except ValidationError as error:
        raise Refused(422, "invalid_rules", "Correct the rule values.", _problems(error)) from error
    db.add(
        RuleSetVersion(
            column_id=column.id,
            version=current.version + 1,
            values=values,
            note=body.note,
            created_by_id=user.id,
        )
    )
    db.commit()


def _problems(error: ValidationError) -> list[str]:
    problems = []
    for problem in error.errors(include_input=False):
        message = problem["msg"].removeprefix("Value error, ")
        field = RuleSet.model_fields.get(str(problem["loc"][0])) if problem["loc"] else None
        problems.append(f"{field.title}: {message}" if field else message)
    return problems


def approve_rules(db: Session, rule_set: RuleSetVersion, user: User) -> ColumnUnit:
    column = db.get(ColumnUnit, rule_set.column_id)
    if rule_set.id != rule_versions(db, column)[0].id:
        raise Refused(409, "not_current", "Only the current version can be approved. Reload the page.")
    if rule_set.approved_at is None:
        rule_set.approved_at, rule_set.approved_by = now(), user
        db.commit()
    return column


@cache
def rule_fields() -> list[RuleFieldOut]:
    limits = RuleSet.model_json_schema()["properties"]
    return [
        RuleFieldOut(
            id=name,
            label=field["title"],
            group=field["group"],
            unit=field["unit"],
            help=field["description"],
            minimum=field["minimum"],
            maximum=field["maximum"],
            step=field["step"],
        )
        for name, field in limits.items()
    ]
