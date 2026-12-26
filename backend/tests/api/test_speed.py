"""Speed that a later change can lose without a wrong result. The tests count SQL statements, not time."""

import pytest
from sqlalchemy import event

from app.db.session import get_engine

from .conftest import COLUMN


@pytest.fixture
def count_statements():
    """Return a function that makes a GET request and returns its SQL statements."""
    seen: list[str] = []

    def note(connection, cursor, statement, *_) -> None:
        seen.append(statement)

    def of(person, path: str) -> list[str]:
        seen.clear()
        response = person.client.get(f"/api{path}")
        assert response.is_success, response.text
        return seen.copy()

    event.listen(get_engine(), "before_cursor_execute", note)
    yield of
    event.remove(get_engine(), "before_cursor_execute", note)


@pytest.mark.parametrize(
    ("path", "most"),
    [
        ("/sites", 11),
        ("/columns/{column}", 12),
        ("/columns/{column}/tags", 6),
        ("/columns/{column}/files", 3),
        ("/columns/{column}/events", 3),
        ("/columns/{column}/rules", 3),
        ("/columns/{column}/runs", 6),
        ("/runs/{run}/periods", 3),
        ("/runs/{run}/quality", 8),
        ("/runs/{run}/deviations", 4),
        ("/deviations/{deviation}", 21),
        ("/deviations/{deviation}/trends", 9 + 10),  # one for each of the ten tags
        ("/deviations/{deviation}/report", 17 + 3),  # one for each of the three charts
    ],
)
def test_a_screen_needs_few_statements(shared, count_statements, path, most):
    person, run = shared
    deviation = person.ok("GET", f"/runs/{run['id']}/deviations")[0]["id"]
    path = path.format(column=person.column_id, run=run["id"], deviation=deviation)
    assert len(count_statements(person, path)) <= most


def test_more_columns_do_not_need_more_statements(engineer, count_statements):
    before = len(count_statements(engineer, "/sites"))
    south = engineer.ok("POST", "/sites", json={"name": "South"})["id"]
    for site, name in ((engineer.site_id, "T-200"), (south, "T-300"), (south, "T-400")):
        engineer.ok("POST", f"/sites/{site}/columns", json=COLUMN | {"name": name})
    assert len(count_statements(engineer, "/sites")) == before
    assert [len(site["columns"]) for site in engineer.ok("GET", "/sites")] == [2, 2]


def test_a_list_of_runs_loads_each_part_once_and_no_large_results(loaded, count_statements):
    path = f"/columns/{loaded.column_id}/runs"
    loaded.analyze("quality")
    before = count_statements(loaded, path)
    assert not any("analysis_run.balance" in statement for statement in before)

    # The next run has another mapping and other rules.
    loaded.map_tags(TI_103=("feed_temperature", "K"))
    loaded.ok("POST", f"/columns/{loaded.column_id}/rules", json={"values": {}, "note": "Second version"})
    loaded.analyze("quality")
    assert len(count_statements(loaded, path)) == len(before)
    assert [run["mapping_version"] for run in loaded.ok("GET", path)] == [2, 1]
