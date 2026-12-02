"""Named permissions: the single map of which roles may perform each action.

Routes and the frontend ask for an action (`invoices.review`), never a role, so
changing who may do something is an edit to this map alone.
"""

PERMISSIONS: dict[str, frozenset[str]] = {
    "events.view": frozenset({"owner", "admin", "staff"}),
    "events.view_drafts": frozenset({"owner", "admin"}),
    "events.edit": frozenset({"owner", "admin"}),
    "invoices.review": frozenset({"owner", "admin"}),
    "staff.manage": frozenset({"owner", "admin"}),
    # Manage owner and admin accounts, and assign those roles.
    "staff.manage_privileged": frozenset({"owner"}),
}


def permissions_for(role: str) -> list[str]:
    """Sorted actions the role may perform; an unknown role gets none."""
    return sorted(action for action, roles in PERMISSIONS.items() if role in roles)


def has_permission(role: str, action: str) -> bool:
    """Whether the role may perform the action; an unknown action is never granted."""
    return role in PERMISSIONS.get(action, frozenset())
