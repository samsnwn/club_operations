"""Named permission map and the `require_permission` dependency factory."""

import pytest

from app.auth.dependencies import require_permission
from app.auth.permissions import PERMISSIONS, has_permission, permissions_for

ADMIN_PERMISSIONS = [
    "events.edit",
    "events.view",
    "events.view_drafts",
    "invoices.review",
    "staff.manage",
]
OWNER_PERMISSIONS = [*ADMIN_PERMISSIONS, "staff.manage_privileged"]


def test_permission_map_is_exact() -> None:
    assert PERMISSIONS == {
        "events.view": {"owner", "admin", "staff"},
        "events.view_drafts": {"owner", "admin"},
        "events.edit": {"owner", "admin"},
        "invoices.review": {"owner", "admin"},
        "staff.manage": {"owner", "admin"},
        "staff.manage_privileged": {"owner"},
    }


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        ("owner", OWNER_PERMISSIONS),
        ("admin", ADMIN_PERMISSIONS),
        ("staff", ["events.view"]),
        ("guest", []),
    ],
)
def test_permissions_for_role(role: str, expected: list[str]) -> None:
    assert permissions_for(role) == expected


def test_unknown_action_is_never_granted() -> None:
    assert not has_permission("owner", "invoices.delete")
    assert has_permission("staff", "events.view")
    assert not has_permission("staff", "invoices.review")


def test_require_permission_rejects_unknown_action() -> None:
    with pytest.raises(ValueError):
        require_permission("invoices.reveiw")
