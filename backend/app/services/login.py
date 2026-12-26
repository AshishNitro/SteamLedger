from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import LoginFailure, User, UserSession, now
from app.errors import Refused
from app.security import digest, new_token, verify_password

MAX_FAILURES = 10  # for one email from one network address
MAX_FAILURES_OF_ADDRESS = 100  # for all emails together
FAILURE_WINDOW = timedelta(minutes=15)


def log_in(db: Session, email: str, password: str, address: str) -> tuple[User, str]:
    """Return the user and a new session token."""
    settings = get_settings()
    source = digest(f"{email}|{address}")
    limits = {source: MAX_FAILURES, digest(address): MAX_FAILURES_OF_ADDRESS}
    db.execute(delete(LoginFailure).where(LoginFailure.at < now() - FAILURE_WINDOW))
    failures = db.execute(
        select(LoginFailure.source, func.count())
        .where(LoginFailure.source.in_(limits))
        .group_by(LoginFailure.source)
    )
    if any(count >= limits[failed] for failed, count in failures):
        raise Refused(429, "too_many_attempts", "Too many failed logins. Wait 15 minutes and try again.")

    # The lock makes a password reset wait, so that the reset also ends the session that starts here.
    user = db.scalar(select(User).where(User.email == email).with_for_update(read=True))
    if email == settings.demo_email and not settings.demo_mode:
        user = None
    if not verify_password(password, user.password_hash if user else None):
        db.add_all(LoginFailure(source=failed) for failed in limits)
        db.commit()
        raise Refused(401, "wrong_login", "The email or password is not correct.")

    token = new_token()
    db.execute(delete(LoginFailure).where(LoginFailure.source == source))
    db.execute(delete(UserSession).where(UserSession.expires_at <= now()))
    expires_at = now() + timedelta(hours=settings.session_hours)
    db.add(UserSession(token_hash=digest(token), user_id=user.id, expires_at=expires_at))
    db.commit()
    return user, token


def log_out(db: Session, token: str) -> None:
    db.execute(delete(UserSession).where(UserSession.token_hash == digest(token)))
    db.commit()
