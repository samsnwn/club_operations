"""Public invoice facade; the invoice service remains the implementation.

Every request is made on behalf of a signed-in user: the facade forwards the
internal service token **and** the caller's username, which the invoice service
uses to attribute confirm/reject actions. The username is taken from the
authenticated session, never from an inbound header.
"""

import logging
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from app.auth.dependencies import require_permission
from app.core.config import get_settings
from app.core.errors import (
    INVOICE_SERVICE_MISCONFIGURED,
    INVOICE_SERVICE_UNAVAILABLE,
    CodedHTTPException,
)
from app.models import User

router = APIRouter(prefix="/invoices", tags=["invoices"])
log = logging.getLogger(__name__)

# Invoice review is the `invoices.review` permission (owner/admin). Staff
# accounts can sign in and manage their own password, but have no access to
# invoice data.
InvoiceReviewer = Annotated[User, Depends(require_permission("invoices.review"))]


def _service_headers(reviewer: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {get_settings().invoice_service_token}",
        "X-Reviewer": reviewer,
    }


# An import runs extraction synchronously in the invoice service and OCR may
# take up to two minutes per scanned file, so it gets its own budget.
IMPORT_TIMEOUT_SECONDS = 900.0


def _upstream_error(response: httpx.Response) -> tuple[Any, str | None]:
    """The service's own `detail`, so the UI shows its message, not raw JSON,
    and its `code` when it sent one as a string (never invented here)."""
    try:
        body = response.json()
    except ValueError:
        return response.text, None
    if not isinstance(body, dict):
        return response.text, None
    code = body.get("code")
    code = code if isinstance(code, str) else None
    if "detail" in body:
        return body["detail"], code
    return response.text, code


def _client() -> httpx.AsyncClient:
    """HTTP client factory for invoice-service calls (test seam)."""
    return httpx.AsyncClient(timeout=30.0)


async def _request(
    method: str,
    path: str,
    *,
    reviewer: str,
    json: dict[str, Any] | None = None,
    raw_response: bool = False,
    timeout: float | None = None,
) -> Any:
    settings = get_settings()
    url = f"{settings.invoice_service_url.rstrip('/')}{path}"
    extra: dict[str, Any] = {} if timeout is None else {"timeout": timeout}
    try:
        async with _client() as client:
            response = await client.request(
                method,
                url,
                headers=_service_headers(reviewer),
                json=json,
                **extra,
            )
    except httpx.RequestError as exc:
        # Connection failures and timeouts alike: a fault of the invoice
        # service, not of the platform, so it must not read as "offline".
        raise CodedHTTPException(
            503,
            "The invoice service isn't responding — try again in a minute.",
            INVOICE_SERVICE_UNAVAILABLE,
        ) from exc
    if response.status_code in (401, 403):
        # The service refused the facade's own credentials (token mismatch).
        # That is a deployment fault, not the signed-in user's session, so it
        # must not reach the browser as an authentication error.
        log.error(
            "Invoice service rejected the internal token (%s) for %s %s",
            response.status_code,
            method,
            path,
        )
        raise CodedHTTPException(
            502,
            "Invoice service rejected the platform's credentials",
            INVOICE_SERVICE_MISCONFIGURED,
        )
    if response.status_code >= 400:
        detail, code = _upstream_error(response)
        if code is None:
            raise HTTPException(status_code=response.status_code, detail=detail)
        raise CodedHTTPException(response.status_code, detail, code)
    if raw_response:
        return response
    return response.json()


@router.post("/import")
async def import_invoices(user: InvoiceReviewer) -> dict:
    return await _request(
        "POST",
        "/api/v1/internal/invoices/import",
        reviewer=user.username,
        timeout=IMPORT_TIMEOUT_SECONDS,
    )


@router.get("/queue")
async def invoice_queue(user: InvoiceReviewer) -> Any:
    """Open invoices only; the service owns the filter and the order."""
    return await _request("GET", "/api/v1/queue", reviewer=user.username)


@router.get("/{invoice_id}")
async def invoice_detail(invoice_id: int, user: InvoiceReviewer) -> Any:
    return await _request("GET", f"/api/v1/queue/{invoice_id}", reviewer=user.username)


@router.get("/{invoice_id}/original")
async def invoice_original(invoice_id: int, user: InvoiceReviewer) -> Response:
    response = await _request(
        "GET",
        f"/api/v1/internal/invoices/{invoice_id}/original",
        reviewer=user.username,
        raw_response=True,
    )
    return Response(
        content=response.content,
        media_type=response.headers.get("content-type"),
        # Captures are untrusted: show them inline, never let the browser
        # sniff a different (active) type out of them.
        headers={"Content-Disposition": "inline", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/{invoice_id}/confirm")
async def confirm_invoice(
    invoice_id: int,
    payload: dict[str, Any],
    user: InvoiceReviewer,
) -> Any:
    return await _request(
        "POST",
        f"/api/v1/queue/{invoice_id}/confirm",
        reviewer=user.username,
        json=payload,
    )


@router.post("/{invoice_id}/reject")
async def reject_invoice(invoice_id: int, user: InvoiceReviewer) -> Any:
    return await _request(
        "POST", f"/api/v1/queue/{invoice_id}/reject", reviewer=user.username
    )
