"""Companies, sites, and users. Only the command line changes them, because the app has no admin screen."""

import secrets

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Organization, Site, SiteMember, User, UserSession
from app.security import hash_password


class AccountProblem(Exception):
    """The message goes to the person who runs the command."""


def add_user(db: Session, organization: str, site: str, email: str, name: str) -> str | None:
    """Give a person access to a site. Return the password of a new user, or None for a known user."""
    company = db.scalar(select(Organization).where(Organization.name == organization))
    user = _find(db, email)
    if user and user.organization != company:
        raise AccountProblem(f"{user.email} belongs to another organization.")
    if company is None:
        company = Organization(name=organization)
        db.add(company)
        db.flush()

    password = None
    if user is None:
        password = _new_password()
        user = User(
            organization_id=company.id, email=email.lower(), name=name, password_hash=hash_password(password)
        )
        db.add(user)

    place = db.scalar(select(Site).where(Site.organization_id == company.id, Site.name == site))
    if place is None:
        place = Site(organization_id=company.id, name=site)
        db.add(place)
    db.flush()
    if db.get(SiteMember, (place.id, user.id)) is None:
        db.add(SiteMember(site_id=place.id, user_id=user.id))
    db.commit()
    return password


def reset_password(db: Session, email: str) -> str:
    """Return a new password. This also ends all sessions of the user."""
    user = _find(db, email)
    if user is None:
        raise AccountProblem(f"No user has the email {email}.")
    password = _new_password()
    user.password_hash = hash_password(password)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.commit()
    return password


def _find(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.lower()))


def _new_password() -> str:
    return secrets.token_urlsafe(12)
