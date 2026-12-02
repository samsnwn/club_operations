"""Stable error codes for faults a client has to tell apart.

The codes cover session problems (no valid session, password change required)
and the invoice relay's own faults. A coded error renders as exactly
`{"detail": <str>, "code": <str>}`. Every other backend error keeps FastAPI's
plain `{"detail": ...}` body.
"""

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

SESSION_REQUIRED = "session_required"
PASSWORD_CHANGE_REQUIRED = "password_change_required"
INVOICE_SERVICE_UNAVAILABLE = "invoice_service_unavailable"
INVOICE_SERVICE_MISCONFIGURED = "invoice_service_misconfigured"


class CodedHTTPException(HTTPException):
    """An `HTTPException` whose response body also carries a stable `code`."""

    def __init__(self, status_code: int, detail: object, code: str) -> None:
        super().__init__(status_code=status_code, detail=detail)
        self.code = code


async def coded_http_exception_handler(
    request: Request, exc: CodedHTTPException
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": exc.code},
        headers=exc.headers,
    )
