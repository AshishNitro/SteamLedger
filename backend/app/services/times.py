"""Plant local time."""

from datetime import UTC, datetime
from functools import lru_cache
from zoneinfo import ZoneInfo, available_timezones

from app.errors import Refused
from app.importer.timestamps import FIRST_YEAR, LAST_YEAR


@lru_cache
def timezones() -> list[str]:
    regions = ("Africa/", "America/", "Asia/", "Atlantic/", "Australia/", "Europe/", "Indian/", "Pacific/")
    return ["UTC", *sorted(name for name in available_timezones() if name.startswith(regions))]


def local_to_utc(local: datetime, timezone: str, *, later: bool) -> datetime:
    """Convert plant time. An hour that occurs twice can mean two times: `later` picks the second one."""
    if local.tzinfo is not None:
        raise Refused(422, "invalid_time", "Send plant local time without a time zone offset.")
    if not FIRST_YEAR <= local.year <= LAST_YEAR:
        raise Refused(422, "invalid_time", f"Check the year {local.year}.")
    zone = ZoneInfo(timezone)
    result = local.replace(tzinfo=zone, fold=int(later)).astimezone(UTC)
    if result.astimezone(zone).replace(tzinfo=None) != local:
        raise Refused(
            422, "invalid_time", f"{local:%d %b %Y %H:%M} does not exist, because the clock moves forward."
        )
    return result
