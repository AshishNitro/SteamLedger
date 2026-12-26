import sys

import pytest
from fastapi.testclient import TestClient

from app.cli import main
from app.db.session import new_session
from app.main import app
from app.services import login
from app.services.accounts import reset_password

from .conftest import PASSWORD, Person, add_user, log_in


@pytest.fixture
def cli(monkeypatch, capsys):
    """Run a command and return the password that it prints, if there is one."""

    def run(*arguments: str) -> str | None:
        monkeypatch.setattr(sys, "argv", ["app.cli", *arguments])
        main()
        _, found, password = capsys.readouterr().out.partition("Password: ")
        return password.split()[0] if found else None

    return run


def add(cli, email: str, organization="Acme", site="Leuna") -> str | None:
    return cli("add-user", "--organization", organization, "--site", site, "--email", email, "--name", "Kim")


def person_with(email: str, password: str) -> Person:
    person = Person(TestClient(app), user=None)
    person.ok("POST", "/auth/login", json={"email": email, "password": password})
    return person


def test_a_new_user_can_log_in_and_sees_only_the_given_site(cli):
    password = add(cli, "Kim@Acme.example")
    add(cli, "lee@acme.example", site="Schkopau")
    person = person_with("kim@acme.example", password)
    assert person.ok("GET", "/auth/me")["organization"] == "Acme"
    assert [site["name"] for site in person.ok("GET", "/sites")] == ["Leuna"]


def test_adding_a_known_user_again_gives_access_to_another_site_and_keeps_the_password(cli):
    password = add(cli, "sam@acme.example")
    assert add(cli, "sam@acme.example", site="Schkopau") is None
    sites = person_with("sam@acme.example", password).ok("GET", "/sites")
    assert {site["name"] for site in sites} == {"Leuna", "Schkopau"}


def test_a_user_of_one_organization_cannot_be_added_to_another(cli):
    password = add(cli, "ray@acme.example")
    with pytest.raises(SystemExit, match="belongs to another organization"):
        add(cli, "ray@acme.example", organization="Rival")
    assert person_with("ray@acme.example", password).ok("GET", "/auth/me")["organization"] == "Acme"


def test_a_password_reset_ends_open_sessions(cli):
    user = add_user()
    before = log_in(user)
    password = cli("reset-password", "--email", user.email)
    assert before.client.get("/api/auth/me").status_code == 401
    old = TestClient(app).post("/api/auth/login", json={"email": user.email, "password": PASSWORD})
    assert old.status_code == 401
    person_with(user.email, password)


def test_a_password_reset_also_ends_a_session_that_starts_at_the_same_moment(at_the_same_moment):
    user = add_user()

    def reset() -> None:
        with new_session() as session:
            reset_password(session, user.email)

    requests = at_the_same_moment(login, "verify_password", reset)
    person = log_in(user)
    requests[0].result()
    assert person.client.get("/api/auth/me").status_code == 401


def test_a_reset_for_an_unknown_email_says_so(cli):
    with pytest.raises(SystemExit, match="No user has the email nobody@acme.example"):
        cli("reset-password", "--email", "nobody@acme.example")
