import os
import tempfile
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from uuid import uuid4

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://columnwise:local-only-password@127.0.0.1:55432/columnwise_test"
)
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="columnwise-test-")
os.environ["DEMO_MODE"] = "true"
assert os.environ["DATABASE_URL"].endswith("_test"), "The tests delete all tables. Use a test database."

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import Connection, create_engine, text  # noqa: E402

from app.db.models import Organization, SiteMember, User  # noqa: E402
from app.db.session import get_engine, new_session  # noqa: E402
from app.jobs.queue import run_worker  # noqa: E402
from app.main import app  # noqa: E402
from app.security import hash_password  # noqa: E402

from .small_plant import HISTORIAN_TAGS, LAB_TESTS, SmallPlant, write_small_plant  # noqa: E402

PASSWORD = "correct horse battery"
PASSWORD_HASH = hash_password(PASSWORD)
COLUMN = {
    "name": "T-100",
    "product": "Methanol",
    "timezone": "Europe/Berlin",
    "grades": [{"name": "A", "min_purity": 99.5}],
    "initial_grade": "A",
    "steam_cost_per_t": 30.0,
    "currency": "EUR",
}


@cache
def new_database() -> Connection:
    """Make empty tables, once for each test run. The result holds a lock until the run ends."""
    server_url, _, name = os.environ["DATABASE_URL"].rpartition("/")
    lock = create_engine(f"{server_url}/postgres", isolation_level="AUTOCOMMIT").connect()
    # A second test run on the same database waits here, because each run deletes all tables.
    lock.execute(text("SELECT pg_advisory_lock(hashtext(:name))"), {"name": name})
    if not lock.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}):
        lock.execute(text(f'CREATE DATABASE "{name}"'))
    with get_engine().begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    command.upgrade(Config(Path(__file__).parents[2] / "alembic.ini"), "head")
    return lock


@pytest.fixture(scope="session", autouse=True)
def database():
    # tests/test_workflow.py uses this fixture too, and pytest then runs it a second time.
    new_database()


@pytest.fixture
def db(database):
    with new_session() as session:
        yield session


@dataclass
class Person:
    """A logged-in user of one organization."""

    client: TestClient
    user: User
    site_id: str = ""
    column_id: str = ""
    files: dict[str, dict] = field(default_factory=dict)

    def ok(self, method: str, path: str, **kwargs):
        response = self.client.request(method, f"/api{path}", **kwargs)
        assert response.is_success, f"{method} {path}: {response.status_code} {response.text}"
        return response.json() if response.content else None

    def upload(self, kind: str, path: Path, date_order: str = "auto") -> dict:
        with path.open("rb") as content:
            return self.ok(
                "POST",
                f"/columns/{self.column_id}/files",
                data={"kind": kind, "date_order": date_order},
                files={"file": (path.name, content)},
            )

    def load(self, plant: SmallPlant) -> None:
        for kind in ("tag_list", "historian", "lab", "events"):
            self.files[kind] = self.upload(kind, getattr(plant, kind))
        run_worker(wait=False)
        self.map_tags()

    def map_tags(self, **changes: tuple[str, str]) -> dict:
        """Map every known tag. Pass tag=(meaning, unit) to change one."""
        wanted = (
            HISTORIAN_TAGS | LAB_TESTS | {name.replace("_", "-"): value for name, value in changes.items()}
        )
        current = self.ok("GET", f"/columns/{self.column_id}/tags")
        items = [
            {"tag_id": tag["id"], "meaning": wanted[tag["name"]][0], "unit": wanted[tag["name"]][1]}
            for tag in current["tags"]
        ]
        edit = {"items": items, "base_version": current["mapping_version"]}
        return self.ok("PUT", f"/columns/{self.column_id}/mapping", json=edit)

    def analyze(self, kind: str = "full") -> dict:
        run = self.ok("POST", f"/columns/{self.column_id}/runs", json={"kind": kind})
        run_worker(wait=False)
        return self.ok("GET", f"/runs/{run['id']}")


def add_user(organization_id=None, site_id=None) -> User:
    with new_session() as session:
        if organization_id is None:
            organization = Organization(name=f"Organization {uuid4()}")
            session.add(organization)
            session.flush()
            organization_id = organization.id
        user = User(
            organization_id=organization_id,
            email=f"{uuid4()}@example.com",
            name="Test Engineer",
            password_hash=PASSWORD_HASH,
        )
        session.add(user)
        session.flush()
        if site_id:
            session.add(SiteMember(site_id=site_id, user_id=user.id))
        session.commit()
        return user


def log_in(user: User) -> Person:
    person = Person(TestClient(app), user)
    person.ok("POST", "/auth/login", json={"email": user.email, "password": PASSWORD})
    return person


def new_engineer() -> Person:
    """A user with an own organization, site, and empty column."""
    person = log_in(add_user())
    person.site_id = person.ok("POST", "/sites", json={"name": "North"})["id"]
    person.column_id = person.ok("POST", f"/sites/{person.site_id}/columns", json=COLUMN)["id"]
    return person


@pytest.fixture
def engineer() -> Person:
    return new_engineer()


@pytest.fixture(scope="session")
def plant(tmp_path_factory) -> SmallPlant:
    return write_small_plant(tmp_path_factory.mktemp("plant"))


@pytest.fixture
def loaded(engineer, plant) -> Person:
    """The engineer after import and mapping, ready to analyze."""
    engineer.load(plant)
    return engineer


@pytest.fixture(scope="module")
def shared(plant) -> tuple[Person, dict]:
    """A loaded engineer and a finished analysis. Only for tests that change nothing."""
    person = new_engineer()
    person.load(plant)
    return person, person.analyze()


@pytest.fixture
def at_the_same_moment(monkeypatch):
    """Let another request arrive in the middle of one: just before a function of the app is called."""
    with ThreadPoolExecutor() as pool:

        def arrange(module, name: str, request: Callable[[], object]) -> list[Future]:
            original, requests = getattr(module, name), []

            def interrupted(*arguments, **more):
                requests.append(pool.submit(request))
                wait(requests, timeout=1)  # a request that waits for a lock goes on later
                return original(*arguments, **more)

            monkeypatch.setattr(module, name, interrupted)
            return requests

        yield arrange
