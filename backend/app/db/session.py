import json
from datetime import datetime
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import get_settings


def _to_json(value: Any) -> str:
    # allow_nan=False: a missing number must be null. NaN is not valid JSON.
    return json.dumps(value, default=datetime.isoformat, allow_nan=False)


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        get_settings().database_url,
        pool_size=10,
        max_overflow=10,
        pool_pre_ping=True,
        connect_args={"options": "-c jit=off"},  # compiling a statement took longer than running it
        json_serializer=_to_json,
        hide_parameters=True,  # keeps plant data out of error logs
    )


def new_session() -> Session:
    return Session(get_engine(), expire_on_commit=False)
