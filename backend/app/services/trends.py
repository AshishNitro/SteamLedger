"""Trend lines for the charts and the report."""

from collections.abc import Collection
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import (
    EventOut,
    ExclusionOut,
    ExpectedBandOut,
    QualityIssueOut,
    TrendSeriesOut,
    TrendsOut,
)
from app.db.models import AnalysisRun, DeviationRow, OperatingPeriod, QualityIssueRow
from app.engine.meanings import MEANINGS

from .runs import mapped_tags, read_values
from .thinning import thin

MAX_POINTS = 1500


def deviation_trends(
    db: Session, deviation: DeviationRow, pad_hours: int, meanings: Collection[str] = MEANINGS
) -> TrendsOut:
    run = deviation.run
    pad = timedelta(hours=pad_hours)
    start = max(deviation.start - pad, datetime.fromisoformat(run.summary["data_start"]))
    end = min(deviation.end + pad, datetime.fromisoformat(run.summary["data_end"]))
    return TrendsOut(
        start=start,
        end=end,
        timezone=run.column.timezone,
        series=_series(db, run, start, end, meanings),
        expected_steam=_expected_steam(db, run, start, end),
        exclusions=_overlapping(ExclusionOut, run.exclusions, start, end),
        issues=[
            QualityIssueOut.model_validate(issue)
            for issue in db.scalars(_inside(QualityIssueRow, run, start, end))
        ],
        events=_overlapping(EventOut, run.events, start, end),
    )


def _overlapping[Kind: (EventOut, ExclusionOut)](
    kind: type[Kind], saved: list[dict], start: datetime, end: datetime
) -> list[Kind]:
    items = [kind.model_validate(item) for item in saved]
    return [item for item in items if item.start < end and item.end > start]


def _inside(table: type, run: AnalysisRun, start: datetime, end: datetime):
    return (
        select(table)
        .where(table.run_id == run.id, table.start < end, table.end > start)
        .order_by(table.start)
    )


def _series(
    db: Session, run: AnalysisRun, start: datetime, end: datetime, meanings: Collection[str]
) -> list[TrendSeriesOut]:
    series = []
    for item in mapped_tags(db, run):
        if item.meaning not in meanings:
            continue
        meaning = MEANINGS[item.meaning]
        values = read_values(db, run, item, start, end)
        possible = values.between(meaning.low, meaning.high).to_numpy()
        is_lab = item.tag.source == "lab"
        series.append(
            TrendSeriesOut(
                meaning=meaning.id,
                label=meaning.label,
                unit=meaning.unit,
                tag=item.tag.name,
                style="points" if is_lab else "line",
                points=thin(values.index, values.to_numpy(), possible, MAX_POINTS, breaks=not is_lab),
            )
        )
    return series


def _expected_steam(db: Session, run: AnalysisRun, start: datetime, end: datetime) -> list[ExpectedBandOut]:
    bands = []
    for period in db.scalars(_inside(OperatingPeriod, run, start, end)):
        if period.expected is None:
            continue
        # The product or feed in t/h, whichever the specific steam of this period is divided by.
        rate = period.metrics["steam_flow"] / period.metrics["specific_steam"]
        bands.append(
            ExpectedBandOut(
                start=period.start,
                end=period.end,
                low=period.expected_low * rate,
                middle=period.expected * rate,
                high=period.expected_high * rate,
            )
        )
    return bands
