"""Service authentication shared by the review and internal routes.

The backend facade authenticates the user and forwards the username in
`X-Reviewer`; that header is only trusted together with the internal service
token. There is no second credential path.
"""

import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException

from app.core.config import get_settings

# `reviewed_by` is String(64) in the model; keep the forwarded identity within it.
MAX_REVIEWER_LENGTH = 64


def internal_token(authorization: Annotated[str | None, Header()] = None) -> None:
    """Require the internal service token (constant-time comparison)."""
    provided = authorization.removeprefix("Bearer ").strip() if authorization else ""
    expected = get_settings().internal_token
    if not (
        provided
        and expected
        and secrets.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))
    ):
        raise HTTPException(status_code=401, detail="Invalid internal service token")


def current_reviewer(
    _: Annotated[None, Depends(internal_token)],
    x_reviewer: Annotated[str | None, Header()] = None,
) -> str:
    """The reviewing identity forwarded by the facade. A bare header never
    authenticates; requests without one (system work) are "backend"."""
    reviewer = (x_reviewer or "").strip()
    return reviewer[:MAX_REVIEWER_LENGTH] if reviewer else "backend"
