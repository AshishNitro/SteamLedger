"""Analysis runs, data quality, and deviations."""

from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.db.models import AnalysisRun
from app.errors import Refused
from app.reporting.report import render_report
from app.services import deviations, runs
from app.services.periods import list_periods
from app.services.trends import deviation_trends

from .deps import CurrentUser, Db, OwnColumn, OwnDeviation, OwnRun
from .schemas import (
    DeviationDetailOut,
    DeviationOut,
    ListedRunOut,
    PeriodsOut,
    QualityOut,
    ReviewIn,
    RunIn,
    RunOut,
    TrendsOut,
)
from .views import deviation_detail_out, deviation_out, quality_out, run_list_out, run_out

router = APIRouter()


def _finished(run: AnalysisRun) -> AnalysisRun:
    if run.status != "done":
        raise Refused(
            409, "not_finished", "This analysis has no result. Wait for it to finish, or start a new one."
        )
    return run


@router.get("/columns/{column_id}/runs")
def list_runs(column: OwnColumn, db: Db) -> list[ListedRunOut]:
    return run_list_out(db, column)


@router.post("/columns/{column_id}/runs", status_code=202)
def start_run(column: OwnColumn, body: RunIn, db: Db, user: CurrentUser) -> RunOut:
    return run_out(runs.start_run(db, column, user, body.kind))


@router.get("/runs/{run_id}")
def get_run(run: OwnRun) -> RunOut:
    return run_out(run)


@router.get("/runs/{run_id}/quality")
def get_quality(run: OwnRun, db: Db) -> QualityOut:
    return quality_out(db, _finished(run))


@router.get("/runs/{run_id}/periods")
def get_periods(run: OwnRun, db: Db) -> PeriodsOut:
    return PeriodsOut(run_id=run.id, periods=list_periods(db, _finished(run).id))


@router.get("/runs/{run_id}/deviations")
def list_deviations(run: OwnRun, db: Db) -> list[DeviationOut]:
    return [deviation_out(deviation) for deviation in deviations.ranked_deviations(db, _finished(run))]


@router.get("/deviations/{deviation_id}")
def get_deviation(deviation: OwnDeviation, db: Db) -> DeviationDetailOut:
    return deviation_detail_out(db, deviation)


@router.get("/deviations/{deviation_id}/trends")
def get_deviation_trends(
    deviation: OwnDeviation, db: Db, pad_hours: Annotated[int, Query(ge=0, le=720)] = 72
) -> TrendsOut:
    return deviation_trends(db, deviation, pad_hours)


@router.put("/deviations/{deviation_id}/review")
def save_review(deviation: OwnDeviation, body: ReviewIn, db: Db, user: CurrentUser) -> DeviationOut:
    deviations.save_review(db, deviation, user, body)
    return deviation_out(deviation)


@router.get("/deviations/{deviation_id}/report")
def download_report(deviation: OwnDeviation, db: Db):
    column, start = deviation.run.column, deviation.start
    file_name = "".join(c if c.isascii() and c.isalnum() else "-" for c in f"{column.name}-{start:%Y-%m-%d}")
    return Response(
        render_report(db, deviation),
        media_type="text/html",
        headers={
            "Content-Disposition": f'attachment; filename="deviation-{file_name}.html"',
            "X-Content-Type-Options": "nosniff",
        },
    )
