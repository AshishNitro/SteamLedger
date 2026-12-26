"""Nobody can see or change data outside their own sites."""

import re

import pytest
from fastapi.testclient import TestClient

from app.jobs.queue import run_worker
from app.main import app

from .conftest import Person, add_user, log_in

ID_ROUTES = [
    (method.upper(), path)
    for path, operations in app.openapi()["paths"].items()
    for method in operations
    if "{" in path
]
READ_ROUTES = [(method, path) for method, path in ID_ROUTES if method == "GET"]


@pytest.fixture(scope="module")
def owner(shared):
    return shared[0]


@pytest.fixture(scope="module")
def ids(shared) -> dict[str, str]:
    """One real id for every id parameter in the API."""
    owner, run = shared
    event = owner.ok("GET", f"/columns/{owner.column_id}/events")[0]
    rules = owner.ok("GET", f"/columns/{owner.column_id}/rules")
    return {
        "site_id": owner.site_id,
        "column_id": owner.column_id,
        "file_id": owner.files["historian"]["id"],
        "event_id": event["id"],
        "rule_set_id": rules["current"]["id"],
        "run_id": run["id"],
        "deviation_id": owner.ok("GET", f"/runs/{run['id']}/deviations")[0]["id"],
    }


def call(routes, person, ids) -> dict[str, int]:
    return {
        f"{method} {path}": person.client.request(
            method, re.sub(r"\{(\w+)\}", lambda match: ids[match[1]], path), json={}
        ).status_code
        for method, path in routes
    }


def test_the_owner_reaches_every_route(owner, ids):
    """Without this, a wrong id would make the tests below pass for no reason."""
    statuses = call(READ_ROUTES, owner, ids)
    assert set(statuses.values()) == {200}, statuses


def test_another_organization_gets_404_everywhere(ids):
    statuses = call(ID_ROUTES, log_in(add_user()), ids)
    assert set(statuses.values()) == {404}, statuses


def test_a_colleague_without_site_access_gets_404_everywhere(owner, ids):
    colleague = log_in(add_user(organization_id=owner.user.organization_id))
    statuses = call(ID_ROUTES, colleague, ids)
    assert set(statuses.values()) == {404}, statuses
    assert colleague.ok("GET", "/sites") == []


def test_a_colleague_with_site_access_sees_the_column(owner):
    colleague = log_in(add_user(owner.user.organization_id, owner.site_id))
    assert colleague.ok("GET", f"/columns/{owner.column_id}")["name"] == "T-100"


def test_every_id_route_needs_a_login(ids):
    statuses = call(ID_ROUTES, Person(TestClient(app), user=None), ids)
    assert set(statuses.values()) == {401}, statuses


def test_plant_data_is_not_cached_and_errors_carry_a_reference(owner):
    for path in (f"/api/columns/{owner.column_id}", "/api/no-such-page"):
        response = owner.client.get(path)
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-request-id"]
    assert set(response.json()) == {"code", "message", "details"}


def test_the_log_names_the_request_but_no_plant_data(engineer, caplog):
    caplog.set_level("INFO")
    content = b"Time,FI-101\n2026-07-20 00:00:00Z,987654.25\n"
    response = engineer.client.post(
        f"/api/columns/{engineer.column_id}/files",
        data={"kind": "historian"},
        files={"file": ("secret.csv", content)},
    )
    run_worker(wait=False)
    assert f"request_id={response.headers['x-request-id']} POST" in caplog.text
    assert "987654" not in caplog.text
    assert "secret.csv" not in caplog.text


def test_the_health_check_needs_no_login(database):
    assert TestClient(app).get("/healthz").json() == {"status": "ok"}


def test_only_the_login_page_works_without_a_login(database):
    visitor = TestClient(app)
    open_routes = {
        path
        for path, operations in app.openapi()["paths"].items()
        if "get" in operations and "{" not in path and visitor.get(path).status_code != 401
    }
    assert open_routes == {"/api/meta"}
