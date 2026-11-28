"""Events API tests: club-local times, validation, drafts, overlaps, activity log."""

import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import sessionmaker

from app.api.v1 import events as events_module
from app.auth.security import hash_password
from app.core.config import Settings
from app.models import ActivityLog, Event, User

PASSWORD = "correct horse battery"
OPTIONAL_FIELDS = (
    "expected_attendance",
    "line_up",
    "promoter_name",
    "promoter_phone",
    "promoter_email",
    "description",
    "internal_notes",
)


def _add_user(factory: sessionmaker, username: str, role: str) -> int:
    with factory() as db:
        user = User(
            username=username,
            password_hash=hash_password(PASSWORD),
            role=role,
            is_active=True,
            must_change_password=False,
        )
        db.add(user)
        db.commit()
        return user.id


def _login(client: TestClient, username: str) -> None:
    response = client.post(
        "/api/v1/auth/login", json={"username": username, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text


@pytest.fixture(name="owner")
def owner_fixture(api_client: TestClient, db_factory: sessionmaker) -> TestClient:
    _add_user(db_factory, "owner", "owner")
    _add_user(db_factory, "staff", "staff")
    _login(api_client, "owner")
    return api_client


@pytest.fixture(name="admin")
def admin_fixture(api_client: TestClient, db_factory: sessionmaker) -> TestClient:
    _add_user(db_factory, "admin", "admin")
    _login(api_client, "admin")
    return api_client


def _create(client: TestClient, **fields) -> dict:
    body = {"name": "Fake Night", "date": "2026-12-11", "start_time": "23:00"}
    body.update(fields)
    response = client.post("/api/v1/events", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _stored(factory: sessionmaker, event_id: int) -> Event:
    with factory() as db:
        return db.get(Event, event_id)


def _log_rows(factory: sessionmaker, event_id: int) -> list[ActivityLog]:
    with factory() as db:
        return (
            db.query(ActivityLog)
            .filter(ActivityLog.record_type == "event")
            .filter(ActivityLog.record_id == event_id)
            .order_by(ActivityLog.id)
            .all()
        )


def test_unknown_club_timezone_fails_settings() -> None:
    with pytest.raises(ValidationError):
        Settings(club_timezone="Fake/Nowhere")


# Creating


@pytest.mark.parametrize("role", ["owner", "admin"])
def test_minimal_create_defaults_to_draft(
    api_client: TestClient, db_factory: sessionmaker, role: str
) -> None:
    _add_user(db_factory, role, role)
    _login(api_client, role)

    body = _create(api_client)

    event = body["event"]
    assert event["status"] == "draft"
    assert event["name"] == "Fake Night"
    assert event["end_time"] is None
    assert event["end_date"] is None
    for field in OPTIONAL_FIELDS:
        assert event[field] is None
    assert body["overlaps"] == []


@pytest.mark.parametrize(
    "fields",
    [
        {"start_time": None},
        {"name": "   "},
        {"name": "x" * 121},
        {"expected_attendance": -1},
        {"expected_attendance": 100001},
        {"promoter_email": "not-an-email"},
        {"promoter_email": "two@@fake.example"},
        {"promoter_email": "fake@localhost"},
        {"budget": 500},
        {"status": "postponed"},
        {"start_time": "23:00+01:00"},
        {"line_up": "x" * 2001},
    ],
)
def test_create_rejects_invalid_fields(owner: TestClient, fields: dict) -> None:
    body = {"name": "Fake Night", "date": "2026-12-11", "start_time": "23:00"}
    body.update(fields)
    body = {key: value for key, value in body.items() if value is not None}

    assert owner.post("/api/v1/events", json=body).status_code == 422


def test_create_trims_text_and_stores_blank_as_null(
    owner: TestClient, db_factory: sessionmaker
) -> None:
    event = _create(
        owner,
        name="  Fake Night  ",
        line_up="  ",
        promoter_email=" promoter@fake.example ",
    )["event"]

    assert event["name"] == "Fake Night"
    assert event["line_up"] is None
    assert event["promoter_email"] == "promoter@fake.example"
    assert _stored(db_factory, event["id"]).line_up is None


# Club-local time


def test_overnight_event_ends_next_day(
    owner: TestClient, db_factory: sessionmaker
) -> None:
    body = _create(owner, date="2026-12-11", start_time="23:00", end_time="05:00")
    event = body["event"]

    assert event["date"] == "2026-12-11"
    assert event["start_time"] == "23:00:00"
    assert event["end_time"] == "05:00:00"
    assert event["end_date"] == "2026-12-12"
    stored = _stored(db_factory, event["id"])
    assert stored.starts_at == datetime(2026, 12, 11, 22, 0)
    assert stored.ends_at == datetime(2026, 12, 12, 4, 0)


def test_overnight_event_across_spring_forward(
    owner: TestClient, db_factory: sessionmaker
) -> None:
    body = _create(owner, date="2027-03-27", start_time="23:00", end_time="05:00")
    event = body["event"]

    stored = _stored(db_factory, event["id"])
    assert stored.starts_at == datetime(2027, 3, 27, 22, 0)
    assert stored.ends_at == datetime(2027, 3, 28, 3, 0)
    assert event["end_time"] == "05:00:00"


def test_start_in_spring_forward_gap_is_rejected(owner: TestClient) -> None:
    response = owner.post(
        "/api/v1/events",
        json={"name": "Fake Night", "date": "2027-03-28", "start_time": "02:30"},
    )

    assert response.status_code == 422
    assert "does not exist" in response.json()["detail"]


def test_end_in_spring_forward_gap_is_rejected(owner: TestClient) -> None:
    response = owner.post(
        "/api/v1/events",
        json={
            "name": "Fake Night",
            "date": "2027-03-27",
            "start_time": "23:00",
            "end_time": "02:30",
        },
    )

    assert response.status_code == 422
    assert "does not exist" in response.json()["detail"]


def test_ambiguous_fall_back_time_takes_first_occurrence(
    owner: TestClient, db_factory: sessionmaker
) -> None:
    event = _create(owner, date="2026-10-25", start_time="02:30")["event"]

    assert _stored(db_factory, event["id"]).starts_at == datetime(2026, 10, 25, 0, 30)
    assert event["start_time"] == "02:30:00"


def test_end_equal_to_start_is_rejected(owner: TestClient) -> None:
    response = owner.post(
        "/api/v1/events",
        json={
            "name": "Fake Night",
            "date": "2026-12-11",
            "start_time": "23:00",
            "end_time": "23:00",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "End time must differ from start time"


# Listing


def test_range_uses_local_start_date(owner: TestClient) -> None:
    event_id = _create(owner, date="2026-11-30", start_time="23:30")["event"]["id"]

    december = owner.get(
        "/api/v1/events", params={"from": "2026-12-01", "to": "2026-12-31"}
    )
    november_30 = owner.get(
        "/api/v1/events", params={"from": "2026-11-30", "to": "2026-11-30"}
    )

    assert december.status_code == 200
    assert event_id not in [event["id"] for event in december.json()]
    assert [event["id"] for event in november_30.json()] == [event_id]


def test_range_is_ordered_by_start(owner: TestClient) -> None:
    late = _create(owner, date="2026-12-12", start_time="22:00")["event"]["id"]
    early = _create(owner, date="2026-12-11", start_time="21:00")["event"]["id"]

    response = owner.get(
        "/api/v1/events", params={"from": "2026-12-01", "to": "2026-12-31"}
    )

    assert [event["id"] for event in response.json()] == [early, late]


@pytest.mark.parametrize(
    ("params", "status"),
    [
        ({"from": "2026-12-10", "to": "2026-12-09"}, 422),
        ({"from": "2026-12-01", "to": "2027-02-02"}, 422),  # 63 days
        ({"from": "2026-12-01", "to": "2027-02-01"}, 200),  # 62 days
        ({"from": "2026-12-01"}, 422),
        ({"to": "2026-12-01"}, 422),
    ],
)
def test_range_limits(owner: TestClient, params: dict, status: int) -> None:
    assert owner.get("/api/v1/events", params=params).status_code == status


# Permissions and drafts


def test_staff_cannot_create_or_patch(
    owner: TestClient, db_factory: sessionmaker
) -> None:
    event_id = _create(owner, status="confirmed")["event"]["id"]
    _login(owner, "staff")

    created = owner.post(
        "/api/v1/events",
        json={"name": "Fake Night", "date": "2026-12-11", "start_time": "23:00"},
    )
    patched = owner.patch(f"/api/v1/events/{event_id}", json={"name": "Other"})

    assert created.status_code == 403
    assert patched.status_code == 403
    assert _stored(db_factory, event_id).name == "Fake Night"


def test_staff_never_sees_drafts(
    owner: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(events_module, "_utcnow", lambda: datetime(2026, 12, 1))
    draft = _create(owner, status="draft")["event"]["id"]
    confirmed = _create(owner, status="confirmed")["event"]["id"]
    cancelled = _create(owner, status="cancelled")["event"]["id"]
    _login(owner, "staff")

    listed = owner.get(
        "/api/v1/events", params={"from": "2026-12-01", "to": "2026-12-31"}
    )
    upcoming = owner.get("/api/v1/events/upcoming")

    assert [event["id"] for event in listed.json()] == [confirmed, cancelled]
    assert [event["id"] for event in upcoming.json()] == [confirmed, cancelled]
    hidden = owner.get(f"/api/v1/events/{draft}")
    assert hidden.status_code == 404
    assert hidden.json()["detail"] == "Event not found"
    assert owner.get(f"/api/v1/events/{confirmed}").status_code == 200
    assert owner.get(f"/api/v1/events/{cancelled}").status_code == 200


def test_owner_sees_drafts(owner: TestClient) -> None:
    draft = _create(owner)["event"]["id"]

    listed = owner.get(
        "/api/v1/events", params={"from": "2026-12-01", "to": "2026-12-31"}
    )

    assert [event["id"] for event in listed.json()] == [draft]
    assert owner.get(f"/api/v1/events/{draft}").status_code == 200


def test_back_to_draft_hides_event_from_staff(owner: TestClient) -> None:
    event_id = _create(owner, status="confirmed")["event"]["id"]
    _login(owner, "staff")
    assert owner.get(f"/api/v1/events/{event_id}").status_code == 200

    _login(owner, "owner")
    patched = owner.patch(f"/api/v1/events/{event_id}", json={"status": "draft"})
    assert patched.status_code == 200
    _login(owner, "staff")

    assert owner.get(f"/api/v1/events/{event_id}").status_code == 404


# Overlaps


def test_overlaps_are_listed_but_never_block(owner: TestClient) -> None:
    first = _create(owner, start_time="20:00", end_time="23:00")["event"]["id"]
    touching = _create(owner, start_time="23:00", end_time="02:00")
    _create(owner, start_time="21:00", end_time="22:00", status="cancelled")

    body = _create(owner, start_time="22:00", end_time="23:00")

    assert touching["overlaps"] == []
    assert [event["id"] for event in body["overlaps"]] == [first]


def test_overlaps_ordered_by_start_and_exclude_self(owner: TestClient) -> None:
    late = _create(owner, start_time="22:00", end_time="23:30")["event"]["id"]
    early = _create(owner, start_time="20:00", end_time="22:30")["event"]["id"]

    body = _create(owner, start_time="21:00", end_time="23:00")
    patched = owner.patch(f"/api/v1/events/{late}", json={"name": "Renamed"})

    assert [event["id"] for event in body["overlaps"]] == [early, late]
    assert body["event"]["id"] not in [event["id"] for event in body["overlaps"]]
    overlap_ids = [event["id"] for event in patched.json()["overlaps"]]
    assert late not in overlap_ids
    assert early in overlap_ids


def test_event_without_end_lasts_twelve_hours_for_overlap(owner: TestClient) -> None:
    open_ended = _create(owner, date="2026-12-11", start_time="20:00")["event"]["id"]

    eleven_later = _create(owner, date="2026-12-12", start_time="07:00")
    twelve_later = _create(owner, date="2026-12-12", start_time="08:00")

    assert [event["id"] for event in eleven_later["overlaps"]] == [open_ended]
    assert open_ended not in [event["id"] for event in twelve_later["overlaps"]]


# Upcoming


def test_upcoming_uses_effective_end(
    owner: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Now is 2026-12-12 02:00 UTC (03:00 in Berlin).
    monkeypatch.setattr(events_module, "_utcnow", lambda: datetime(2026, 12, 12, 2))
    later = _create(owner, date="2026-12-13", start_time="22:00")["event"]["id"]
    overnight = _create(owner, date="2026-12-11", start_time="23:00", end_time="05:00")
    running = overnight["event"]["id"]
    _create(owner, date="2026-12-11", start_time="20:00", end_time="23:00")  # ended
    _create(owner, date="2026-12-11", start_time="13:00")  # no end, > 12 h ago
    open_recent = _create(owner, date="2026-12-11", start_time="16:00")["event"]["id"]

    response = owner.get("/api/v1/events/upcoming")

    assert response.status_code == 200
    assert [event["id"] for event in response.json()] == [
        open_recent,
        running,
        later,
    ]


# Patching and the activity log


def test_create_writes_created_row(owner: TestClient, db_factory: sessionmaker) -> None:
    event_id = _create(owner)["event"]["id"]

    rows = _log_rows(db_factory, event_id)

    assert len(rows) == 1
    assert rows[0].action == "event.created"
    assert rows[0].changed_fields is None
    assert rows[0].username == "owner"
    assert rows[0].record_type == "event"
    assert rows[0].record_id == event_id


def test_patch_logs_only_changed_fields(
    owner: TestClient, db_factory: sessionmaker
) -> None:
    event_id = _create(owner, line_up="Fake DJ")["event"]["id"]

    response = owner.patch(
        f"/api/v1/events/{event_id}", json={"name": "New Name", "line_up": "Fake DJ"}
    )

    assert response.status_code == 200
    assert response.json()["event"]["name"] == "New Name"
    rows = _log_rows(db_factory, event_id)
    assert [row.action for row in rows] == ["event.created", "event.updated"]
    assert json.loads(rows[1].changed_fields) == ["name"]
    assert rows[1].username == "owner"


def test_cancel_and_restore_are_logged(
    owner: TestClient, db_factory: sessionmaker
) -> None:
    event_id = _create(owner, status="confirmed")["event"]["id"]

    cancelled = owner.patch(f"/api/v1/events/{event_id}", json={"status": "cancelled"})
    restored = owner.patch(f"/api/v1/events/{event_id}", json={"status": "confirmed"})

    assert cancelled.json()["event"]["status"] == "cancelled"
    assert restored.json()["event"]["status"] == "confirmed"
    rows = _log_rows(db_factory, event_id)
    assert [row.action for row in rows] == [
        "event.created",
        "event.cancelled",
        "event.updated",
    ]
    assert json.loads(rows[1].changed_fields) == ["status"]
    assert json.loads(rows[2].changed_fields) == ["status"]


def test_patch_logs_sorted_fields_and_recomputes_times(
    owner: TestClient, db_factory: sessionmaker
) -> None:
    event_id = _create(owner, end_time="05:00")["event"]["id"]

    response = owner.patch(
        f"/api/v1/events/{event_id}",
        json={"start_time": "22:00", "date": "2026-12-12", "expected_attendance": 300},
    )

    assert response.status_code == 200
    stored = _stored(db_factory, event_id)
    assert stored.starts_at == datetime(2026, 12, 12, 21, 0)
    assert stored.ends_at == datetime(2026, 12, 13, 4, 0)
    rows = _log_rows(db_factory, event_id)
    assert json.loads(rows[-1].changed_fields) == [
        "date",
        "expected_attendance",
        "start_time",
    ]


def test_unchanged_patch_writes_nothing(
    owner: TestClient, db_factory: sessionmaker
) -> None:
    event = _create(owner, end_time="05:00", line_up="Fake DJ")["event"]

    response = owner.patch(
        f"/api/v1/events/{event['id']}",
        json={
            "name": " Fake Night ",
            "date": "2026-12-11",
            "start_time": "23:00",
            "end_time": "05:00",
            "status": "draft",
            "line_up": "Fake DJ",
            "description": "",
        },
    )

    assert response.status_code == 200
    assert response.json() == {"event": event, "overlaps": []}
    assert len(_log_rows(db_factory, event["id"])) == 1


def test_patch_null_end_time_clears_end(owner: TestClient) -> None:
    event_id = _create(owner, end_time="05:00", line_up="Fake DJ")["event"]["id"]

    response = owner.patch(
        f"/api/v1/events/{event_id}", json={"end_time": None, "line_up": None}
    )

    event = response.json()["event"]
    assert event["end_time"] is None
    assert event["end_date"] is None
    assert event["line_up"] is None


@pytest.mark.parametrize("field", ["name", "date", "start_time", "status"])
def test_patch_null_required_field_is_rejected(owner: TestClient, field: str) -> None:
    event_id = _create(owner)["event"]["id"]

    response = owner.patch(f"/api/v1/events/{event_id}", json={field: None})

    assert response.status_code == 422


def test_patch_rejects_gap_time_and_unknown_fields(owner: TestClient) -> None:
    event_id = _create(owner, date="2027-03-28", start_time="20:00")["event"]["id"]

    gap = owner.patch(f"/api/v1/events/{event_id}", json={"start_time": "02:30"})
    unknown = owner.patch(f"/api/v1/events/{event_id}", json={"budget": 1})

    assert gap.status_code == 422
    assert "does not exist" in gap.json()["detail"]
    assert unknown.status_code == 422


def test_unknown_id_is_not_found(owner: TestClient) -> None:
    patched = owner.patch("/api/v1/events/999", json={"name": "Fake"})
    fetched = owner.get("/api/v1/events/999")

    assert patched.status_code == 404
    assert patched.json()["detail"] == "Event not found"
    assert fetched.status_code == 404
    assert fetched.json()["detail"] == "Event not found"


def test_requires_sign_in(api_client: TestClient) -> None:
    assert api_client.get("/api/v1/events/upcoming").status_code == 401
