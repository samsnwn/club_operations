"""Conversion between club-local wall-clock times and stored naive UTC.

Ambiguous fall-back times take their first occurrence (`fold=0`); times that
fall into a spring-forward gap do not exist and are rejected.
"""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.core.config import get_settings

# How long an event without an end is assumed to last.
DEFAULT_DURATION = timedelta(hours=12)


class NonexistentLocalTime(ValueError):
    """The wall-clock time is skipped by a clock change in the club timezone."""


def club_zone() -> ZoneInfo:
    return ZoneInfo(get_settings().club_timezone)


def _local_to_utc(local_date: date, local_time: time) -> tuple[datetime, datetime]:
    zone = club_zone()
    local = datetime.combine(local_date, local_time).replace(tzinfo=zone, fold=0)
    return local, local.astimezone(UTC)


def local_to_utc(local_date: date, local_time: time) -> datetime:
    """Naive UTC for a club-local date and time; raises for a non-existent time."""
    local, utc = _local_to_utc(local_date, local_time)
    round_trip = utc.astimezone(local.tzinfo).replace(tzinfo=None)
    if round_trip != local.replace(tzinfo=None):
        raise NonexistentLocalTime(
            f"{local_time:%H:%M} does not exist on {local_date.isoformat()}"
            f" in {get_settings().club_timezone}"
        )
    return utc.replace(tzinfo=None)


def local_midnight_utc(local_date: date) -> datetime:
    """Naive UTC of the start of a club-local day, used for date-range filters."""
    return _local_to_utc(local_date, time())[1].replace(tzinfo=None)


def utc_to_local(utc: datetime) -> datetime:
    """Naive club-local wall-clock time for a stored naive UTC datetime."""
    return utc.replace(tzinfo=UTC).astimezone(club_zone()).replace(tzinfo=None)


def event_range(
    local_date: date, start_time: time, end_time: time | None
) -> tuple[datetime, datetime | None]:
    """Stored `(starts_at, ends_at)`; an end earlier than the start is next day.

    Raises `ValueError` when the end equals the start, and
    `NonexistentLocalTime` when either end of the range does not exist.
    """
    starts_at = local_to_utc(local_date, start_time)
    if end_time is None:
        return starts_at, None
    if end_time == start_time:
        raise ValueError("End time must differ from start time")
    end_date = local_date + timedelta(days=1) if end_time < start_time else local_date
    return starts_at, local_to_utc(end_date, end_time)


def effective_end(starts_at: datetime, ends_at: datetime | None) -> datetime:
    return ends_at if ends_at is not None else starts_at + DEFAULT_DURATION
