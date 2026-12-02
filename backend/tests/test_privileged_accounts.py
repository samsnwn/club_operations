"""Owner-only account rules: refusal messages and the order of the checks."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.auth.security import hash_password
from app.models import User

PASSWORD = "correct horse battery"
CREATE_REFUSED = {"detail": "Admins can only create staff accounts"}
MANAGE_REFUSED = {"detail": "Admins can only manage staff accounts"}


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


def _sign_in(client: TestClient, factory: sessionmaker, role: str) -> int:
    """Create an account with the role, sign in as it and return its id."""
    user_id = _add_user(factory, role, role)
    response = client.post(
        "/api/v1/auth/login", json={"username": role, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return user_id


@pytest.mark.parametrize("role", ["admin", "owner"])
def test_admin_cannot_create_privileged_account(
    api_client: TestClient, db_factory: sessionmaker, role: str
) -> None:
    _sign_in(api_client, db_factory, "admin")

    response = api_client.post(
        "/api/v1/users",
        json={"username": "new", "password": "temporary-password", "role": role},
    )

    assert response.status_code == 403
    assert response.json() == CREATE_REFUSED


def test_admin_cannot_patch_admin_account(
    api_client: TestClient, db_factory: sessionmaker
) -> None:
    _sign_in(api_client, db_factory, "admin")
    other = _add_user(db_factory, "other", "admin")

    response = api_client.patch(f"/api/v1/users/{other}", json={"is_active": False})

    assert response.status_code == 403
    assert response.json() == MANAGE_REFUSED


def test_admin_cannot_reset_admin_password(
    api_client: TestClient, db_factory: sessionmaker
) -> None:
    _sign_in(api_client, db_factory, "admin")
    other = _add_user(db_factory, "other", "admin")

    response = api_client.post(
        f"/api/v1/users/{other}/reset-password",
        json={"new_password": "temporary-password"},
    )

    assert response.status_code == 403
    assert response.json() == MANAGE_REFUSED


@pytest.mark.parametrize("role", ["admin", "owner"])
def test_admin_cannot_assign_privileged_role(
    api_client: TestClient, db_factory: sessionmaker, role: str
) -> None:
    _sign_in(api_client, db_factory, "admin")
    worker = _add_user(db_factory, "worker", "staff")

    response = api_client.patch(f"/api/v1/users/{worker}", json={"role": role})

    assert response.status_code == 403
    assert response.json() == MANAGE_REFUSED


def test_admin_patching_own_account_fails_target_check_first(
    api_client: TestClient, db_factory: sessionmaker
) -> None:
    admin = _sign_in(api_client, db_factory, "admin")

    response = api_client.patch(f"/api/v1/users/{admin}", json={"is_active": False})

    assert response.status_code == 403
    assert response.json() == MANAGE_REFUSED


def test_owner_cannot_change_own_role(
    api_client: TestClient, db_factory: sessionmaker
) -> None:
    owner = _sign_in(api_client, db_factory, "owner")

    response = api_client.patch(f"/api/v1/users/{owner}", json={"role": "admin"})

    assert response.status_code == 409
    assert response.json() == {"detail": "You cannot change your own role or status"}


def test_owner_can_assign_privileged_role(
    api_client: TestClient, db_factory: sessionmaker
) -> None:
    _sign_in(api_client, db_factory, "owner")
    worker = _add_user(db_factory, "worker", "staff")

    response = api_client.patch(f"/api/v1/users/{worker}", json={"role": "admin"})

    assert response.status_code == 200
    assert response.json()["role"] == "admin"
