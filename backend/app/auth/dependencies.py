"""Request-time authentication dependencies.

`authenticated_user` resolves the cookie to an active account.
`current_user` additionally blocks accounts that must still choose a password,
which is what all normal API routes depend on.
"""

from collections.abc import Callable
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.permissions import PERMISSIONS, has_permission
from app.auth.sessions import COOKIE_NAME, lookup_session
from app.core.errors import (
    PASSWORD_CHANGE_REQUIRED,
    SESSION_REQUIRED,
    CodedHTTPException,
)
from app.db.base import get_db
from app.models import User


def authenticated_user(
    db: Annotated[Session, Depends(get_db)],
    session_token: Annotated[str | None, Cookie(alias=COOKIE_NAME)] = None,
) -> User:
    if not session_token:
        raise CodedHTTPException(401, "Not authenticated", SESSION_REQUIRED)
    session = lookup_session(db, session_token)
    if session is None:
        raise CodedHTTPException(401, "Session expired", SESSION_REQUIRED)
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise CodedHTTPException(401, "Account is not active", SESSION_REQUIRED)
    return user


def current_user(
    user: Annotated[User, Depends(authenticated_user)],
) -> User:
    if user.must_change_password:
        raise CodedHTTPException(
            403, "Password change required", PASSWORD_CHANGE_REQUIRED
        )
    return user


def require_permission(action: str) -> Callable[..., User]:
    """Dependency factory: allow only roles granted `action` (on top of `current_user`).

    An action missing from the map fails here, at definition time, so a typo
    cannot silently lock a route.
    """
    if action not in PERMISSIONS:
        raise ValueError(f"Unknown permission: {action}")

    def dependency(
        user: Annotated[User, Depends(current_user)],
    ) -> User:
        if not has_permission(user.role, action):
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user

    return dependency
