"""Stable error codes for the service's own faults.

A coded error renders as exactly `{"detail": <str>, "code": <str>}`; the
backend relay passes `code` through so callers can tell faults apart without
parsing messages. Auth and validation errors keep FastAPI's plain body.
"""

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

DRIVE_UNAVAILABLE = "drive_unavailable"
DRIVE_ACCESS_REFUSED = "drive_access_refused"
IMPORT_RUNNING = "import_running"
INVOICE_NOT_FOUND = "invoice_not_found"
ALREADY_DECIDED = "already_decided"
REQUIRED_FIELDS_MISSING = "required_fields_missing"


class CodedHTTPException(HTTPException):
    """An `HTTPException` whose response body also carries a stable `code`."""

    def __init__(self, status_code: int, detail: str, code: str) -> None:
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
