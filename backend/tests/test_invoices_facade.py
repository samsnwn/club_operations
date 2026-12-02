# Invoice facade tests against a mocked invoice-service transport.
#
# The facade's HTTP layer is exercised through httpx.MockTransport via the
# `_client()` test seam: request paths, forwarded auth headers and error
# translation are all asserted against recorded requests. Every test signs in
# through the real login flow.

import json
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.api.v1 import invoices
from app.auth.security import hash_password
from app.core.config import get_settings
from app.models import User

PASSWORD = "correct horse battery"


def _add_user(factory: sessionmaker, username: str, role: str) -> None:
    with factory() as db:
        db.add(
            User(
                username=username,
                password_hash=hash_password(PASSWORD),
                role=role,
                is_active=True,
                must_change_password=False,
            )
        )
        db.commit()


def _login(client: TestClient, username: str) -> None:
    response = client.post(
        "/api/v1/auth/login", json={"username": username, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text


@pytest.fixture(name="client")
def client_fixture(api_client: TestClient, db_factory: sessionmaker) -> TestClient:
    """Signed in as an owner, who holds `invoices.review`."""
    _add_user(db_factory, "tester", "owner")
    _login(api_client, "tester")
    return api_client


def _use_service(monkeypatch: pytest.MonkeyPatch, handler: Any) -> None:
    """Point the facade at a mock invoice-service for this test."""

    def factory() -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(handler))

    monkeypatch.setattr(invoices, "_client", factory)


def test_staff_cannot_reach_invoice_routes(
    monkeypatch: pytest.MonkeyPatch,
    api_client: TestClient,
    db_factory: sessionmaker,
) -> None:
    """Staff accounts may sign in, but invoice data is owner/admin only."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("the invoice service must not be called for staff")

    _use_service(monkeypatch, handler)
    _add_user(db_factory, "staffer", "staff")
    _login(api_client, "staffer")
    assert api_client.get("/api/v1/invoices/queue").status_code == 403
    assert api_client.post("/api/v1/invoices/import").status_code == 403


def test_admin_can_reach_invoice_routes(
    monkeypatch: pytest.MonkeyPatch,
    api_client: TestClient,
    db_factory: sessionmaker,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"count": 0, "items": []})

    _use_service(monkeypatch, handler)
    _add_user(db_factory, "admin1", "admin")
    _login(api_client, "admin1")
    assert api_client.get("/api/v1/invoices/queue").status_code == 200


def test_queue_forwards_no_status_parameter(
    monkeypatch: pytest.MonkeyPatch,
    client: TestClient,
) -> None:
    """The service lists open invoices only; a client `?status=` is dropped."""
    requested: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(dict(request.url.params))
        return httpx.Response(200, json={"count": 0, "items": []})

    _use_service(monkeypatch, handler)
    assert client.get("/api/v1/invoices/queue").status_code == 200
    assert client.get("/api/v1/invoices/queue?status=confirmed").status_code == 200
    assert requested == [{}, {}]


def test_facade_forwards_internal_service_token(
    monkeypatch: pytest.MonkeyPatch,
    client: TestClient,
) -> None:
    seen: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["authorization"] = request.headers.get("authorization")
        seen["reviewer"] = request.headers.get("x-reviewer")
        seen["path"] = request.url.path
        return httpx.Response(200, json={"count": 0, "items": []})

    _use_service(monkeypatch, handler)
    assert client.get("/api/v1/invoices/queue").status_code == 200
    assert seen["path"] == "/api/v1/queue"
    assert seen["authorization"] == f"Bearer {get_settings().invoice_service_token}"
    assert seen["reviewer"] == "tester"


def test_facade_ignores_client_supplied_reviewer(
    monkeypatch: pytest.MonkeyPatch,
    client: TestClient,
) -> None:
    seen: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["reviewer"] = request.headers.get("x-reviewer")
        return httpx.Response(200, json={"count": 0, "items": []})

    _use_service(monkeypatch, handler)
    response = client.get(
        "/api/v1/invoices/queue",
        headers={"X-Reviewer": "someone-else"},
    )

    assert response.status_code == 200
    assert seen["reviewer"] == "tester"


def test_confirm_forwards_reviewer_and_payload(
    monkeypatch: pytest.MonkeyPatch,
    client: TestClient,
) -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["reviewer"] = request.headers.get("x-reviewer")
        seen["path"] = request.url.path
        seen["json"] = request.content
        return httpx.Response(
            200, json={"id": 7, "status": "confirmed", "reviewed_by": "tester"}
        )

    _use_service(monkeypatch, handler)
    payload = {"gross": 1190.0, "supplier": "Muster", "invoice_date": "2026-11-04"}
    response = client.post("/api/v1/invoices/7/confirm", json=payload)

    assert response.status_code == 200
    assert response.json()["reviewed_by"] == "tester"
    assert seen["reviewer"] == "tester"
    assert seen["path"] == "/api/v1/queue/7/confirm"
    # Dates are forwarded verbatim as ISO text.
    assert json.loads(seen["json"]) == payload


def test_import_hits_internal_endpoint(
    monkeypatch: pytest.MonkeyPatch, client: TestClient
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if (
            request.method == "POST"
            and request.url.path == "/api/v1/internal/invoices/import"
        ):
            return httpx.Response(200, json={"new_invoices": 2})
        return httpx.Response(500, text="unexpected call")

    _use_service(monkeypatch, handler)
    assert client.post("/api/v1/invoices/import").json() == {"new_invoices": 2}


def test_unavailable_service_maps_to_503(
    monkeypatch: pytest.MonkeyPatch, client: TestClient
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    _use_service(monkeypatch, handler)
    response = client.get("/api/v1/invoices/queue")
    assert response.status_code == 503
    assert response.json()["detail"] == (
        "The invoice service isn't responding — try again in a minute."
    )


def _raise(error: type[httpx.RequestError]) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error("simulated", request=request)

    return handler


def _upstream(status: int, body: dict[str, Any]) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body)

    return handler


UNAVAILABLE = "The invoice service isn't responding — try again in a minute."
MISCONFIGURED = "Invoice service rejected the platform's credentials"
TOKEN_REFUSED = {"detail": "Invalid internal service token"}


@pytest.mark.parametrize(
    ("handler", "status", "detail", "code"),
    [
        (_raise(httpx.ConnectError), 503, UNAVAILABLE, "invoice_service_unavailable"),
        (_raise(httpx.ReadTimeout), 503, UNAVAILABLE, "invoice_service_unavailable"),
        (
            _upstream(401, TOKEN_REFUSED),
            502,
            MISCONFIGURED,
            "invoice_service_misconfigured",
        ),
        (
            _upstream(403, TOKEN_REFUSED),
            502,
            MISCONFIGURED,
            "invoice_service_misconfigured",
        ),
        (
            _upstream(
                503,
                {"detail": "Google Drive unavailable", "code": "drive_unavailable"},
            ),
            503,
            "Google Drive unavailable",
            "drive_unavailable",
        ),
        (
            _upstream(
                502,
                {
                    "detail": "Google Drive access refused",
                    "code": "drive_access_refused",
                },
            ),
            502,
            "Google Drive access refused",
            "drive_access_refused",
        ),
        (
            _upstream(
                404, {"detail": "Invoice not found", "code": "invoice_not_found"}
            ),
            404,
            "Invoice not found",
            "invoice_not_found",
        ),
        (
            _upstream(409, {"detail": "Already rejected", "code": "already_decided"}),
            409,
            "Already rejected",
            "already_decided",
        ),
        (
            _upstream(
                422,
                {
                    "detail": "Required before confirming: supplier",
                    "code": "required_fields_missing",
                },
            ),
            422,
            "Required before confirming: supplier",
            "required_fields_missing",
        ),
        # An upstream error without a code: the relay must not invent one.
        (
            _upstream(404, {"detail": "Not Found"}),
            404,
            "Not Found",
            None,
        ),
    ],
    ids=[
        "connect-error",
        "read-timeout",
        "upstream-401",
        "upstream-403",
        "drive-unavailable",
        "drive-access-refused",
        "not-found",
        "already-decided",
        "required-fields-missing",
        "no-code",
    ],
)
def test_relay_translates_invoice_service_faults(
    monkeypatch: pytest.MonkeyPatch,
    client: TestClient,
    handler: Any,
    status: int,
    detail: str,
    code: str | None,
) -> None:
    _use_service(monkeypatch, handler)
    response = client.post("/api/v1/invoices/import")
    assert response.status_code == status
    body = response.json()
    assert body["detail"] == detail
    if code is None:
        assert "code" not in body
    else:
        assert body["code"] == code


@pytest.mark.parametrize("upstream_status", [401, 403])
def test_service_credential_failure_is_not_a_user_auth_error(
    monkeypatch: pytest.MonkeyPatch, client: TestClient, upstream_status: int
) -> None:
    """A token mismatch between the services must not look like an expired
    session to the browser."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            upstream_status, json={"detail": "Invalid internal service token"}
        )

    _use_service(monkeypatch, handler)
    response = client.get("/api/v1/invoices/queue")
    assert response.status_code == 502
    assert "token" not in response.json()["detail"].lower()


def test_import_gets_a_longer_timeout_than_other_calls(
    monkeypatch: pytest.MonkeyPatch,
    client: TestClient,
) -> None:
    """OCR makes an import far slower than the default per-call budget."""
    timeouts: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        timeouts[request.url.path] = request.extensions["timeout"]["read"]
        return httpx.Response(200, json={"new_invoices": 0, "count": 0, "items": []})

    _use_service(monkeypatch, handler)
    client.post("/api/v1/invoices/import")
    client.get("/api/v1/invoices/queue")
    assert (
        timeouts["/api/v1/internal/invoices/import"] == invoices.IMPORT_TIMEOUT_SECONDS
    )
    assert timeouts["/api/v1/queue"] < invoices.IMPORT_TIMEOUT_SECONDS


def test_original_streamed_inline(
    monkeypatch: pytest.MonkeyPatch, client: TestClient
) -> None:
    pdf = b"%PDF-1.5 handwritten test capture"

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        return httpx.Response(
            200, content=pdf, headers={"content-type": "application/pdf"}
        )

    _use_service(monkeypatch, handler)
    response = client.get("/api/v1/invoices/7/original")
    assert response.status_code == 200
    assert response.content == pdf
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == "inline"
    # Captures are untrusted: the browser must not second-guess the type.
    assert response.headers["x-content-type-options"] == "nosniff"
