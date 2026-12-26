import asyncio
from uuid import UUID

from procrastinate.jobs import Status
from sqlalchemy import text

from app.db.session import new_session
from app.services import files, runs

from .queue import queue

MAX_ATTEMPTS = 3


@queue.task(name="import_file")
def import_file(file_id: str) -> None:
    files.import_file(UUID(file_id))


@queue.task(name="delete_file")
def delete_file(file_id: str) -> None:
    files.delete_file(UUID(file_id))


@queue.task(name="analyze_run")
def analyze_run(run_id: str) -> None:
    runs.execute(UUID(run_id))


@queue.periodic(cron="* * * * *")
@queue.task(name="recover_stopped_jobs", queueing_lock="recover")
async def recover_stopped_jobs(timestamp: int) -> None:
    """Restart jobs whose worker died. Give up on a job that keeps killing its worker."""
    for job in await queue.job_manager.get_stalled_jobs():
        if job.attempts < MAX_ATTEMPTS:
            await queue.job_manager.retry_job(job)
        else:
            await queue.job_manager.finish_job(job, status=Status.FAILED, delete_job=False)
    await asyncio.to_thread(_fail_rows_without_a_job)


def _fail_rows_without_a_job() -> None:
    lost = """
        NOT EXISTS (SELECT FROM procrastinate_jobs j WHERE j.id = job_id AND j.status IN ('todo', 'doing'))
    """
    with new_session() as db:
        db.execute(
            text(
                f"UPDATE data_file SET status = 'failed', error = :error "
                f"WHERE status IN ('queued', 'importing') AND {lost}"
            ),
            {"error": "The import stopped several times. The file may be too large. Try fewer days."},
        )
        db.execute(
            text(
                f"UPDATE data_file SET error = :error WHERE status = 'deleting' AND error IS NULL AND {lost}"
            ),
            {"error": files.DELETION_STOPPED},
        )
        db.execute(
            text(
                f"UPDATE analysis_run SET status = 'failed', error = :error, finished_at = now() "
                f"WHERE status IN ('queued', 'running') AND {lost}"
            ),
            {"error": "The analysis stopped several times. Start it again."},
        )
        db.commit()
