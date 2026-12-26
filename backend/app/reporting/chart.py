"""A small static SVG trend for the report."""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from markupsafe import Markup, escape

from app.api.schemas import TrendSeriesOut, TrendsOut

WIDTH, HEIGHT = 900, 220
LEFT, RIGHT, TOP, BOTTOM = 60, 10, 24, 26
MOST_DAY_LABELS = 8


@dataclass(frozen=True)
class _Scale:
    start_ms: float
    end_ms: float
    low: float
    high: float

    def x(self, ms: float) -> float:
        inside = min(max(ms, self.start_ms), self.end_ms)
        return LEFT + (inside - self.start_ms) / (self.end_ms - self.start_ms) * (WIDTH - LEFT - RIGHT)

    def y(self, value: float) -> float:
        return HEIGHT - BOTTOM - (value - self.low) / (self.high - self.low) * (HEIGHT - TOP - BOTTOM)


def draw_trend(trends: TrendsOut, meaning: str, start: datetime, end: datetime) -> Markup:
    """Draw one series. The time from start to end is shaded, and steam gets its expected range."""
    series = next(series for series in trends.series if series.meaning == meaning)
    bands = trends.expected_steam if meaning == "steam_flow" else []
    values = [value for _, value in series.points if value is not None]
    values += [limit for band in bands for limit in (band.low, band.high)]
    if not values:
        return Markup("<p>No values in this time range.</p>")
    margin = (max(values) - min(values)) * 0.05 or 1
    scale = _Scale(_ms(trends.start), _ms(trends.end), min(values) - margin, max(values) + margin)

    left, right = scale.x(_ms(start)), scale.x(_ms(end))
    height = HEIGHT - TOP - BOTTOM
    shapes = [f'<rect class="case" x="{left:.1f}" y="{TOP}" width="{right - left:.1f}" height="{height}"/>']
    for band in bands:
        x, top, bottom = scale.x(_ms(band.start)), scale.y(band.high), scale.y(band.low)
        width = scale.x(_ms(band.end)) - x
        shapes.append(
            f'<rect class="range" x="{x:.1f}" y="{top:.1f}" width="{width:.1f}" height="{bottom - top:.1f}"/>'
        )
    shapes.append(_marks(series, scale))
    title = escape(f"{series.label} ({series.unit})")
    return Markup(
        f'<svg class="{meaning}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="{title}">'
        f'<text x="{LEFT}" y="14" class="title">{title}</text>'
        f"{''.join(shapes)}{_axes(scale, trends.timezone)}</svg>"
    )


def _ms(moment: datetime) -> float:
    return moment.timestamp() * 1000


def _marks(series: TrendSeriesOut, scale: _Scale) -> str:
    if series.style == "points":
        return "".join(
            f'<circle cx="{scale.x(ms):.1f}" cy="{scale.y(value):.1f}" r="2.5"/>'
            for ms, value in series.points
        )
    path, pen = [], "M"
    for ms, value in series.points:
        if value is None:
            pen = "M"
            continue
        path.append(f"{pen}{scale.x(ms):.1f} {scale.y(value):.1f}")
        pen = "L"
    return f'<path d="{" ".join(path)}"/>'


def _axes(scale: _Scale, timezone: str) -> str:
    labels = []
    for step in range(3):
        value = scale.low + (scale.high - scale.low) * step / 2
        labels.append(
            f'<text x="{LEFT - 6}" y="{scale.y(value) + 4:.1f}" text-anchor="end">{value:.4g}</text>'
        )
    for midnight in _midnights(scale, ZoneInfo(timezone)):
        x = scale.x(_ms(midnight))
        labels.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{TOP}" y2="{HEIGHT - BOTTOM}"/>')
        labels.append(f'<text x="{x:.1f}" y="{HEIGHT - 8}" text-anchor="middle">{midnight:%d %b}</text>')
    return "".join(labels)


def _midnights(scale: _Scale, zone: ZoneInfo) -> list[datetime]:
    """Plant midnights inside the chart, thinned out so that their labels fit."""
    first, last = (datetime.fromtimestamp(ms / 1000, zone) for ms in (scale.start_ms, scale.end_ms))
    days = [
        datetime.combine(first.date() + timedelta(days=day), time(), zone)
        for day in range(1, (last.date() - first.date()).days + 1)
    ]
    return days[:: len(days) // MOST_DAY_LABELS + 1]
