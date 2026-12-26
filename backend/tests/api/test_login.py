import hashlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.config import get_settings
from app.db.models import User, UserSession, now
from app.main import app
from app.security import verify_password
from app.services import login as login_service
from app.services.demo import add_demo_user_and_site

from .conftest import PASSWORD, add_user, log_in


def test_login_sets_a_protected_cookie_and_returns_the_user():
    user = add_user()
    client = TestClient(app)
    response = client.post("/api/auth/login", json={"email": user.email.upper(), "password": PASSWORD})
    assert response.json()["email"] == user.email
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert client.get("/api/auth/me").json()["organization"].startswith("Organization")


def test_wrong_password_and_unknown_user_get_the_same_answer():
    client = TestClient(app)
    wrong = client.post("/api/auth/login", json={"email": add_user().email, "password": "wrong"})
    unknown = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_repeated_wrong_passwords_block_even_the_right_one():
    user = add_user()
    client = TestClient(app)
    for _ in range(10):
        client.post("/api/auth/login", json={"email": user.email, "password": "wrong"})
    response = client.post("/api/auth/login", json={"email": user.email, "password": PASSWORD})
    assert response.status_code == 429
    assert response.json()["code"] == "too_many_attempts"


def test_one_address_cannot_try_a_password_on_many_users(monkeypatch):
    monkeypatch.setattr(login_service, "MAX_FAILURES_OF_ADDRESS", 5)
    attacker = TestClient(app, client=("203.0.113.5", 1))
    for number in range(5):
        attacker.post("/api/auth/login", json={"email": f"user{number}@example.com", "password": "wrong"})
    user = add_user()
    login = {"email": user.email, "password": PASSWORD}
    assert attacker.post("/api/auth/login", json=login).status_code == 429
    assert TestClient(app, client=("203.0.113.6", 1)).post("/api/auth/login", json=login).is_success


def test_many_logins_at_once_do_not_fill_the_memory(monkeypatch):
    # One password check needs 32 MB. The API container has 640 MB.
    lock, running, most = threading.Lock(), 0, 0

    def slow_scrypt(*_, **__):
        nonlocal running, most
        with lock:
            running += 1
            most = max(most, running)
        time.sleep(0.02)
        with lock:
            running -= 1
        return b""

    monkeypatch.setattr(hashlib, "scrypt", slow_scrypt)
    with ThreadPoolExecutor(20) as pool:
        list(pool.map(lambda _: verify_password("x", "00:00"), range(20)))
    assert most <= 4


def test_logout_ends_the_session_on_the_server():
    person = log_in(add_user())
    stolen = dict(person.client.cookies)
    person.ok("POST", "/auth/logout")
    assert TestClient(app, cookies=stolen).get("/api/auth/me").status_code == 401


def test_expired_session_is_refused(db):
    person = log_in(add_user())
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == person.user.id)
        .values(expires_at=now() - timedelta(seconds=1))
    )
    db.commit()
    assert person.client.get("/api/auth/me").status_code == 401


def test_the_database_holds_no_usable_password_or_token(db):
    person = log_in(add_user())
    token = next(iter(person.client.cookies.values()))
    session = db.scalar(select(UserSession).where(UserSession.user_id == person.user.id))
    assert token.encode() not in session.token_hash
    assert PASSWORD not in db.get(User, person.user.id).password_hash


@pytest.mark.parametrize(
    ("origin", "allowed"),
    [
        ("http://localhost:8090", True),
        ("http://127.0.0.1:8090", True),
        ("https://evil.example", False),
        ("null", False),
    ],
)
def test_writes_from_another_website_are_refused(origin, allowed):
    person = log_in(add_user())
    response = person.client.post("/api/sites", json={"name": "X"}, headers={"Origin": origin})
    assert response.is_success is allowed


def test_demo_login_is_shown_only_in_demo_mode(monkeypatch):
    client = TestClient(app)
    assert client.get("/api/meta").json()["demo_login"]["email"] == "engineer@demo.example"
    monkeypatch.setattr(get_settings(), "demo_mode", False)
    assert client.get("/api/meta").json()["demo_login"] is None


def test_the_demo_user_cannot_log_in_after_demo_mode_is_switched_off(monkeypatch, db):
    settings = get_settings()
    add_demo_user_and_site(db)
    login = {"email": settings.demo_email, "password": settings.demo_password}
    assert TestClient(app).post("/api/auth/login", json=login).is_success
    monkeypatch.setattr(settings, "demo_mode", False)
    assert TestClient(app).post("/api/auth/login", json=login).status_code == 401
