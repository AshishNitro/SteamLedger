"""The report of one deviation: a single HTML file that opens without the app and prints to PDF."""

from datetime import datetime
from zoneinfo import ZoneInfo

from jinja2 import Environment, PackageLoader, StrictUndefined
from sqlalchemy.orm import Session

from app.config import APP_NAME
from app.db.models import DeviationRow, now
from app.engine.meanings import MEANINGS
from app.services.periods import comparable_periods
from app.services.rules import rule_fields
from app.services.runs import files_of_run, mapped_tags
from app.services.trends import deviation_trends

from .chart import draw_trend

PAD_HOURS = 72
CHARTS = ("steam_flow", "distillate_purity", "feed_flow")
HEADINGS = {
    "high_steam": "steam use higher than comparable periods",
    "off_spec_steam": "high steam use while the product is off-spec",
}
LEVELS = {"investigate": "Investigate", "watch": "Watch"}
CONCLUSIONS = {"useful": "Useful", "known": "Already known", "false": "False alarm", "unclear": "Unclear"}

_templates = Environment(
    loader=PackageLoader("app.reporting", "."), autoescape=True, undefined=StrictUndefined, trim_blocks=True
)


def render_report(db: Session, deviation: DeviationRow) -> str:
    run, column = deviation.run, deviation.run.column
    zone = ZoneInfo(column.timezone)
    trends = deviation_trends(db, deviation, PAD_HOURS, CHARTS)

    def local(time: datetime | str) -> str:
        moment = datetime.fromisoformat(time) if isinstance(time, str) else time
        return f"{moment.astimezone(zone):%d %b %Y %H:%M}"

    return _templates.get_template("report.html.j2").render(
        app_name=APP_NAME,
        created_at=now(),
        local=local,
        column=column,
        run=run,
        files=files_of_run(run),
        deviation=deviation,
        heading=HEADINGS[deviation.kind],
        level=LEVELS[deviation.level],
        review=deviation.review,
        conclusions=CONCLUSIONS,
        currency=run.settings["currency"],
        steam_cost=run.settings["steam_cost_per_t"],
        comparables=comparable_periods(db, deviation),
        exclusions=trends.exclusions,
        pad_hours=PAD_HOURS,
        charts=[draw_trend(trends, meaning, deviation.start, deviation.end) for meaning in CHARTS],
        tags=[(MEANINGS[item.meaning].label, item.tag.name, item.unit) for item in mapped_tags(db, run)],
        rules=[(field, run.rule_set.values[field.id]) for field in rule_fields()],
    )
