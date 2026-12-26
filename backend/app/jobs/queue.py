"""Background jobs, stored in PostgreSQL."""

import asyncio
import sys
from uuid import UUID

from procrastinate import App, PsycopgConnector
from sqlalchemy.orm import Session

from app.config import get_settings

queue = App(
    connector=PsycopgConnector(conninfo=get_settings().libpq_url, min_size=1, max_size=4),
    import_paths=["app.jobs.tasks"],
)


def enqueue(db: Session, task: str, column_id: UUID, **arguments: str) -> int:
    """Add a job in the caller's transaction, so a row and its job are saved together or not at all.

    Jobs of one column run one after the other.
    """
    connection = db.connection().connection.driver_connection
    return queue.configure_task(task, lock=str(column_id), connection=connection).defer(**arguments)


def run_worker(wait: bool) -> None:
    """Run jobs until stopped, or only the waiting ones when wait is False."""

    async def work() -> None:
        async with queue.open_async():
            await queue.run_worker_async(wait=wait, install_signal_handlers=wait, delete_jobs="successful")

    # psycopg does not support the default event loop on Windows.
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(work(), loop_factory=loop_factory)
