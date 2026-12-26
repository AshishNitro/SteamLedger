from collections import Counter
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.schemas import MappingIn, SuggestionOut, TagOut, TagsOut
from app.db.models import ColumnUnit, Mapping, Tag, TagInfo, TagMapping, User
from app.engine.meanings import MEANINGS
from app.engine.units import compatible
from app.errors import Refused
from app.importer.suggest import known_units, suggest


def current_mapping(db: Session, column: ColumnUnit) -> Mapping | None:
    return current_mappings(db, [column.id]).get(column.id)


def current_mappings(db: Session, column_ids: list[UUID]) -> dict[UUID, Mapping]:
    """The newest mapping of each column that has one."""
    newest = (
        select(Mapping)
        .where(Mapping.column_id.in_(column_ids))
        .order_by(Mapping.column_id, Mapping.version.desc())
        .options(selectinload(Mapping.items).joinedload(TagMapping.tag).defer(Tag.spark))
        .ext(distinct_on(Mapping.column_id))
    )
    return {mapping.column_id: mapping for mapping in db.scalars(newest)}


def list_tags(db: Session, column: ColumnUnit) -> TagsOut:
    mapping = current_mapping(db, column)
    chosen = {item.tag_id: item for item in mapping.items} if mapping else {}
    # A plant's own list can have thousands of tags, so only the rows for the tags of this column are loaded.
    rows = db.execute(
        select(Tag, TagInfo)
        .outerjoin(TagInfo, (TagInfo.column_id == Tag.column_id) & (TagInfo.name == Tag.name))
        .where(Tag.column_id == column.id)
        .order_by(Tag.source, Tag.name)
    )
    tags = [_describe(tag, chosen.get(tag.id), info) for tag, info in rows]
    _drop_shared_suggestions(tags)
    return TagsOut(
        tags=tags,
        mapping_version=mapping and mapping.version,
        confirmed_at=mapping and mapping.created_at,
        confirmed_by=mapping and mapping.created_by.name,
    )


def _describe(tag: Tag, item: TagMapping | None, info: TagInfo | None) -> TagOut:
    description = info.description if info else ""
    unit = tag.file_unit or (info.unit if info else "")
    suggestion = None if item else suggest(tag.name, description, unit, tag.source)
    return TagOut.of(
        tag,
        description=description,
        file_unit=unit,
        known_units=known_units(unit),
        meaning=item and item.meaning,
        unit=item and item.unit,
        suggestion=suggestion and SuggestionOut.of(suggestion),
    )


def _drop_shared_suggestions(tags: list[TagOut]) -> None:
    """One meaning belongs to one tag. When two tags compete, the engineer has to choose."""
    wanted = Counter(tag.suggestion.meaning for tag in tags if tag.suggestion)
    wanted.update(tag.meaning for tag in tags if tag.meaning)
    for tag in tags:
        if tag.suggestion and wanted[tag.suggestion.meaning] > 1:
            tag.suggestion = None


def save_mapping(db: Session, column: ColumnUnit, user: User, body: MappingIn) -> None:
    tags = {tag.id: tag for tag in db.scalars(select(Tag).where(Tag.column_id == column.id))}
    problems = _mapping_problems(body, tags)
    if problems:
        raise Refused(422, "invalid_mapping", "Correct the tag mapping.", problems)

    current = current_mapping(db, column)
    wanted = {(item.tag_id, item.meaning, item.unit) for item in body.items}
    if current and wanted == {(item.tag_id, item.meaning, item.unit) for item in current.items}:
        return
    if body.base_version != (current and current.version):
        raise Refused(
            409,
            "mapping_changed",
            "Someone changed the tags after you opened this page. Reload and try again.",
        )
    _add_version(db, column.id, current, user.id, wanted)
    try:
        db.commit()
    except IntegrityError as error:
        raise Refused(409, "mapping_changed", "Someone changed the tags at the same time. Reload.") from error


def _add_version(
    db: Session, column_id: UUID, current: Mapping | None, user_id: UUID, items: set[tuple[int, str, str]]
) -> None:
    db.add(
        Mapping(
            column_id=column_id,
            version=current.version + 1 if current else 1,
            created_by_id=user_id,
            items=[TagMapping(tag_id=tag_id, meaning=meaning, unit=unit) for tag_id, meaning, unit in items],
        )
    )


def ask_again(db: Session, column: ColumnUnit, tag: Tag, user_id: UUID) -> None:
    """Take a tag out of the mapping, because what an engineer confirmed no longer holds."""
    current = current_mapping(db, column)
    items = {(item.tag_id, item.meaning, item.unit) for item in current.items} if current else set()
    left = {item for item in items if item[0] != tag.id}
    if left != items:
        _add_version(db, column.id, current, user_id, left)
        db.flush()


def _mapping_problems(body: MappingIn, tags: dict[int, Tag]) -> list[str]:
    problems = []
    for item in body.items:
        tag, meaning = tags.get(item.tag_id), MEANINGS.get(item.meaning)
        if tag is None or meaning is None:
            problems.append("The mapping contains an unknown tag or meaning. Reload the page.")
        elif tag.source != meaning.source:
            expected = "laboratory file" if meaning.source == "lab" else "historian file"
            problems.append(f"{tag.name}: {meaning.label} must come from a {expected}.")
        elif not compatible(item.unit, item.meaning):
            problems.append(f"{tag.name}: {item.unit} is not a unit for {meaning.label}.")
    for meaning_id, count in Counter(item.meaning for item in body.items).items():
        if count > 1 and meaning_id in MEANINGS:
            problems.append(f"{MEANINGS[meaning_id].label}: choose one tag only.")
    for tag_id, count in Counter(item.tag_id for item in body.items).items():
        if count > 1 and tag_id in tags:
            problems.append(f"{tags[tag_id].name}: choose one meaning only.")
    return problems
