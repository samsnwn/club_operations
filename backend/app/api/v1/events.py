"""Hand-entered club events.

Owners and admins enter times in the club's local timezone; they are stored as
naive UTC. Users without `events.view_drafts` never see a draft. Every change
writes one append-only activity row in the same commit.
"""

import datetime as dt
import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)
from sqlalchemy import and_, or_
from sqlalchemy.orm import Query as OrmQuery
from sqlalchemy.orm import Session

from app.auth.dependencies import require_permission
from app.auth.permissions import has_permission
from app.db.base import get_db
from app.events.timing import (
    DEFAULT_DURATION,
    effective_end,
    event_range,
    local_midnight_utc,
    utc_to_local,
)
from app.models import ActivityLog, Event, User

router = APIRouter(prefix="/events", tags=["events"])

Viewer = Annotated[User, Depends(require_permission("events.view"))]
Editor = Annotated[User, Depends(require_permission("events.edit"))]

MAX_RANGE_DAYS = 62
UPCOMING_LIMIT = 100

Status = Literal["draft", "confirmed", "cancelled"]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]


def _naive_time(value: dt.time) -> dt.time:
    if value.tzinfo is not None:
        raise ValueError("Times are club-local and must not carry a timezone offset")
    return value


LocalTime = Annotated[dt.time, AfterValidator(_naive_time)]


def _text(max_length: int):
    return Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=max_length)
    ]


def _is_email(value: str) -> bool:
    if any(char.isspace() for char in value) or value.count("@") != 1:
        return False
    local, _, domain = value.partition("@")
    return bool(local) and "." in domain


class _OptionalFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    end_time: LocalTime | None = None
    expected_attendance: int | None = Field(default=None, ge=0, le=100000)
    line_up: _text(2000) | None = None
    promoter_name: _text(120) | None = None
    promoter_phone: _text(40) | None = None
    promoter_email: _text(254) | None = None
    description: _text(5000) | None = None
    internal_notes: _text(5000) | None = None

    @field_validator(
        "line_up",
        "promoter_name",
        "promoter_phone",
        "promoter_email",
        "description",
        "internal_notes",
    )
    @classmethod
    def _blank_to_none(cls, value: str | None, info: ValidationInfo) -> str | None:
        if not value:
            return None
        if info.field_name == "promoter_email" and not _is_email(value):
            raise ValueError("Invalid email address")
        return value


class CreateEventPayload(_OptionalFields):
    name: Name
    date: dt.date
    start_time: LocalTime
    status: Status = "draft"


class UpdateEventPayload(_OptionalFields):
    name: Name | None = None
    date: dt.date | None = None
    start_time: LocalTime | None = None
    status: Status | None = None

    @field_validator("name", "date", "start_time", "status")
    @classmethod
    def _not_null(cls, value):
        # Only runs for fields present in the body; these cannot be cleared.
        if value is None:
            raise ValueError("Field cannot be null")
        return value


# API fields an event exposes, apart from `id` and the derived `end_date`.
EDITABLE_FIELDS = (
    "name",
    "date",
    "start_time",
    "end_time",
    "status",
    "expected_attendance",
    "line_up",
    "promoter_name",
    "promoter_phone",
    "promoter_email",
    "description",
    "internal_notes",
)
TIME_FIELDS = {"date", "start_time", "end_time"}


def _utcnow() -> dt.datetime:
    """Current naive UTC; a single seam so tests can fix "now"."""
    return dt.datetime.now(dt.UTC).replace(tzinfo=None)


def _public(event: Event) -> dict:
    start = utc_to_local(event.starts_at)
    end = utc_to_local(event.ends_at) if event.ends_at is not None else None
    return {
        "id": event.id,
        "name": event.name,
        "date": start.date(),
        "start_time": start.time(),
        "end_time": end.time() if end is not None else None,
        "end_date": end.date() if end is not None else None,
        "status": event.status,
        "expected_attendance": event.expected_attendance,
        "line_up": event.line_up,
        "promoter_name": event.promoter_name,
        "promoter_phone": event.promoter_phone,
        "promoter_email": event.promoter_email,
        "description": event.description,
        "internal_notes": event.internal_notes,
    }


def _stored_range(
    date: dt.date, start_time: dt.time, end_time: dt.time | None
) -> tuple[dt.datetime, dt.datetime | None]:
    try:
        return event_range(date, start_time, end_time)
    except ValueError as exc:  # includes NonexistentLocalTime
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _ends_after(moment: dt.datetime):
    """SQL filter: the event's effective end is later than `moment`."""
    return or_(
        Event.ends_at > moment,
        and_(Event.ends_at.is_(None), Event.starts_at > moment - DEFAULT_DURATION),
    )


def _overlaps(db: Session, event: Event) -> list[dict]:
    others = (
        db.query(Event)
        .filter(
            Event.id != event.id,
            Event.status != "cancelled",
            Event.starts_at < effective_end(event.starts_at, event.ends_at),
            _ends_after(event.starts_at),
        )
        .order_by(Event.starts_at, Event.id)
        .all()
    )
    return [_public(other) for other in others]


def _visible(query: OrmQuery, user: User) -> OrmQuery:
    if not has_permission(user.role, "events.view_drafts"):
        query = query.filter(Event.status != "draft")
    return query


def _log(db: Session, actor: User, action: str, event: Event, changed=None) -> None:
    db.add(
        ActivityLog(
            username=actor.username,
            action=action,
            record_type="event",
            record_id=event.id,
            occurred_at=_utcnow(),
            changed_fields=json.dumps(sorted(changed)) if changed else None,
        )
    )


def _saved(db: Session, event: Event) -> dict:
    return {"event": _public(event), "overlaps": _overlaps(db, event)}


@router.post("", status_code=201)
def create_event(
    payload: CreateEventPayload,
    actor: Editor,
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    starts_at, ends_at = _stored_range(
        payload.date, payload.start_time, payload.end_time
    )
    event = Event(
        name=payload.name,
        starts_at=starts_at,
        ends_at=ends_at,
        status=payload.status,
        expected_attendance=payload.expected_attendance,
        line_up=payload.line_up,
        promoter_name=payload.promoter_name,
        promoter_phone=payload.promoter_phone,
        promoter_email=payload.promoter_email,
        description=payload.description,
        internal_notes=payload.internal_notes,
    )
    db.add(event)
    db.flush()
    _log(db, actor, "event.created", event)
    db.commit()
    return _saved(db, event)


@router.patch("/{event_id}")
def update_event(
    event_id: int,
    payload: UpdateEventPayload,
    actor: Editor,
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")

    current = _public(event)
    merged = {field: current[field] for field in EDITABLE_FIELDS}
    for field in payload.model_fields_set:
        merged[field] = getattr(payload, field)
    changed = sorted(
        field for field in EDITABLE_FIELDS if merged[field] != current[field]
    )
    if not changed:
        return _saved(db, event)

    if TIME_FIELDS.intersection(changed):
        event.starts_at, event.ends_at = _stored_range(
            merged["date"], merged["start_time"], merged["end_time"]
        )
    for field in changed:
        if field not in TIME_FIELDS:
            setattr(event, field, merged[field])

    cancelled = merged["status"] == "cancelled" and current["status"] != "cancelled"
    action = "event.cancelled" if cancelled else "event.updated"
    _log(db, actor, action, event, changed)
    db.commit()
    return _saved(db, event)


@router.get("")
def list_events(
    user: Viewer,
    db: Annotated[Session, Depends(get_db)],
    from_: Annotated[dt.date, Query(alias="from")],
    to: dt.date,
) -> list[dict]:
    if to < from_:
        raise HTTPException(status_code=422, detail="`to` must not be before `from`")
    if (to - from_).days > MAX_RANGE_DAYS:
        raise HTTPException(
            status_code=422, detail=f"Range must not exceed {MAX_RANGE_DAYS} days"
        )
    query = db.query(Event).filter(
        Event.starts_at >= local_midnight_utc(from_),
        Event.starts_at < local_midnight_utc(to + dt.timedelta(days=1)),
    )
    events = _visible(query, user).order_by(Event.starts_at, Event.id).all()
    return [_public(event) for event in events]


@router.get("/upcoming")
def upcoming_events(
    user: Viewer,
    db: Annotated[Session, Depends(get_db)],
) -> list[dict]:
    query = db.query(Event).filter(_ends_after(_utcnow()))
    events = (
        _visible(query, user)
        .order_by(Event.starts_at, Event.id)
        .limit(UPCOMING_LIMIT)
        .all()
    )
    return [_public(event) for event in events]


@router.get("/{event_id}")
def get_event(
    event_id: int,
    user: Viewer,
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    event = db.get(Event, event_id)
    # A hidden draft answers exactly like a missing id.
    if event is None or (
        event.status == "draft" and not has_permission(user.role, "events.view_drafts")
    ):
        raise HTTPException(status_code=404, detail="Event not found")
    return _public(event)
