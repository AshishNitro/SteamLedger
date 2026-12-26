import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException

from app.api import auth, columns, results
from app.api.guard import Guard, error_response
from app.api.schemas import ErrorOut
from app.config import APP_NAME
from app.db.session import get_engine
from app.errors import Refused

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(
    title=f"{APP_NAME} API",
    version="0.1.0",
    responses={"4XX": {"model": ErrorOut}},
    generate_unique_id_function=lambda route: route.name,
)
for module in (auth, columns, results):
    app.include_router(module.router, prefix="/api")
app.add_middleware(Guard)


@app.get("/healthz", include_in_schema=False)
def check_health() -> dict[str, str]:
    with get_engine().connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.exception_handler(HTTPException)
def show_refusal(request: Request, error: HTTPException) -> JSONResponse:
    if isinstance(error, Refused):
        return error_response(error.status_code, error.code, error.detail, error.details)
    code = {404: "not_found", 405: "wrong_method", 413: "too_large"}.get(error.status_code, "bad_request")
    return error_response(error.status_code, code, error.detail)


@app.exception_handler(RequestValidationError)
def show_invalid_input(request: Request, error: RequestValidationError) -> JSONResponse:
    details = [
        f"{'.'.join(str(part) for part in problem['loc'][1:])}: {problem['msg']}"
        for problem in error.errors()
    ]
    return error_response(422, "invalid_input", "Check the values and try again.", details)


@app.exception_handler(IntegrityError)
def show_conflict(request: Request, error: IntegrityError) -> JSONResponse:
    return error_response(
        409, "conflict", "Someone else changed this at the same time. Reload and try again."
    )
