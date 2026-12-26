from fastapi import APIRouter, Request, Response

from app.config import APP_NAME, get_settings
from app.engine.meanings import MEANINGS
from app.engine.types import EXCLUDING_EVENTS
from app.services.login import log_in, log_out
from app.services.times import timezones

from .deps import SESSION_COOKIE, CurrentUser, Db
from .schemas import EventTypeOut, LoginIn, MeaningOut, MetaOut, UserOut
from .views import user_out

router = APIRouter()

EVENT_TYPES = {
    "shutdown": ("Shutdown", "The column does not make product. Include the restart."),
    "grade_change": ("Grade change", "The time to change to another product grade."),
    "calibration": ("Calibration", "A sensor shows test values."),
    "quality_override": ("Quality override", "Operators run the column differently to correct quality."),
    "maintenance": ("Maintenance", "Work that does not stop the column. The data stays in the analysis."),
}


@router.get("/meta")
def get_meta() -> MetaOut:
    settings = get_settings()
    return MetaOut(
        app_name=APP_NAME,
        demo_login=LoginIn(email=settings.demo_email, password=settings.demo_password)
        if settings.demo_mode
        else None,
        meanings=[MeaningOut.model_validate(meaning) for meaning in MEANINGS.values()],
        event_types=[
            EventTypeOut(id=id, label=label, excluded=id in EXCLUDING_EVENTS, help=help)
            for id, (label, help) in EVENT_TYPES.items()
        ],
        timezones=timezones(),
        max_upload_mb=settings.max_upload_mb,
    )


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: Db) -> UserOut:
    settings = get_settings()
    user, token = log_in(db, body.email, body.password, request.client.host)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )
    return user_out(user)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Db, user: CurrentUser) -> None:
    log_out(db, request.cookies[SESSION_COOKIE])
    response.delete_cookie(SESSION_COOKIE)


@router.get("/auth/me")
def get_me(user: CurrentUser) -> UserOut:
    return user_out(user)
