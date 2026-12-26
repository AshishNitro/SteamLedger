"""Demo data. It goes through the same upload, import, and analysis as a plant's own files."""

import tempfile
import time
from dataclasses import asdict
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.schemas import ColumnIn, MappingIn, MappingItem, RunKind
from app.config import get_settings
from app.db.models import AnalysisRun, ColumnUnit, Organization, Site, SiteMember, Tag, User
from app.db.session import new_session
from app.importer import miniplant
from app.jobs.queue import run_worker
from app.security import hash_password
from app.simulator.export import write_files
from app.simulator.plant import simulate

from .columns import active_run_id, create_column, setup_state
from .files import receive
from .runs import start_run
from .tags import save_mapping

SIMULATED = "Simulated data"
LABORATORY = "Real laboratory data from TUM, CC BY 4.0. No steam measurement."
MINIPLANT_MAPPING = {
    "M101": ("feed_flow", "kg/h"),
    "M102": ("distillate_flow", "kg/h"),
    "M103": ("bottoms_flow", "kg/h"),
    "PIC101": ("column_pressure", "mbar"),
    "T114": ("top_temperature", "degC"),
    "T101": ("bottom_temperature", "degC"),
    "T116": ("feed_temperature", "degC"),
}


def add_simulated_column() -> None:
    with new_session() as db:
        user, site = add_demo_user_and_site(db)
        if _has_result(db, site, SIMULATED):
            return
        plant = simulate()
        settings = asdict(plant.column)
        with tempfile.TemporaryDirectory() as folder:
            files = write_files(plant, Path(folder))
            _add_column(db, site, user, settings, SIMULATED, files, plant.mapping, "full")


def add_miniplant_column() -> None:
    with new_session() as db:
        user, site = add_demo_user_and_site(db)
        if _has_result(db, site, LABORATORY):
            return
        with tempfile.TemporaryDirectory() as folder:
            files = miniplant.convert(miniplant.download(Path(folder)), Path(folder))
            settings = {
                "name": "Mini-plant (real data)",
                "product": "Water",
                "timezone": "Europe/Berlin",
                "grades": [{"name": "Water", "min_purity": 99.0}],
                "initial_grade": "Water",
            }
            _add_column(db, site, user, settings, LABORATORY, files, MINIPLANT_MAPPING, "quality")


def add_demo_user_and_site(db: Session) -> tuple[User, Site]:
    settings = get_settings()
    db.execute(insert(Organization).values(name="Demo Chemicals").on_conflict_do_nothing())
    organization = db.scalars(select(Organization).where(Organization.name == "Demo Chemicals")).one()
    password_hash = hash_password(settings.demo_password)
    db.execute(
        insert(User)
        .values(
            organization_id=organization.id,
            email=settings.demo_email,
            name="Demo Engineer",
            password_hash=password_hash,
        )
        .on_conflict_do_update(index_elements=["email"], set_={"password_hash": password_hash})
    )
    user = db.scalars(select(User).where(User.email == settings.demo_email)).one()
    db.execute(
        insert(Site)
        .values(organization_id=organization.id, name="Demo site", location="Fictional plant")
        .on_conflict_do_nothing()
    )
    site = db.scalars(
        select(Site).where(Site.organization_id == organization.id, Site.name == "Demo site")
    ).one()
    db.execute(insert(SiteMember).values(site_id=site.id, user_id=user.id).on_conflict_do_nothing())
    db.commit()
    return user, site


def _has_result(db: Session, site: Site, note: str) -> bool:
    finished = (
        select(AnalysisRun.id)
        .join(ColumnUnit, ColumnUnit.id == AnalysisRun.column_id)
        .where(ColumnUnit.site_id == site.id, ColumnUnit.data_note == note, AnalysisRun.status == "done")
    )
    return db.scalar(finished.limit(1)) is not None


def _add_column(
    db: Session,
    site: Site,
    user: User,
    settings: dict,
    note: str,
    files: dict[str, Path],
    mapping: dict[str, tuple[str, str]],
    kind: RunKind,
) -> None:
    body = ColumnIn(**settings)
    column = db.scalar(select(ColumnUnit).where(ColumnUnit.site_id == site.id, ColumnUnit.name == body.name))
    if column is None:
        column = create_column(db, site, user, body)
        column.data_note, column.is_simulated = note, note == SIMULATED
        db.commit()
    for file_kind, path in files.items():
        with path.open("rb") as content:
            receive(db, column, user, file_kind, "auto", path.name, content)
    _finish_jobs(db, column)

    tags = db.scalars(select(Tag).where(Tag.column_id == column.id, Tag.name.in_(mapping)))
    items = [
        MappingItem(tag_id=tag.id, meaning=mapping[tag.name][0], unit=mapping[tag.name][1]) for tag in tags
    ]
    save_mapping(db, column, user, MappingIn(items=items))
    start_run(db, column, user, kind)
    _finish_jobs(db, column)


def _finish_jobs(db: Session, column: ColumnUnit) -> None:
    """Run the waiting jobs. A worker that already runs can take some of them, so also wait for that one."""
    run_worker(wait=False)
    while setup_state(db, column).files_pending or active_run_id(db, column):
        db.commit()
        time.sleep(1)
