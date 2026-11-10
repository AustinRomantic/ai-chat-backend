import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.security import verify_password
from app.db.session import SessionLocal
from app.models.user import User
from app.repositories import user_repository


def make_payload() -> dict[str, str]:
    return {
        "email": " Day23.Test@Example.com ",
        "display_name": " 学习用户 ",
        "password": "  Learn-Day23!  ",
    }


def test_register_success_and_password_hash(client) -> None:
    response = client.post(
        "/auth/register",
        json=make_payload(),
    )

    assert response.status_code == 201

    body = response.json()

    assert set(body) == {
        "id",
        "email",
        "display_name",
        "created_at",
    }

    assert body["email"] == "day23.test@example.com"
    assert body["display_name"] == "学习用户"

    with SessionLocal() as db:
        user = db.scalar(
            select(User).where(
                User.id == uuid.UUID(body["id"])
            )
        )

        assert user is not None
        assert user.password_hash is not None

        assert (
            user.password_hash
            != make_payload()["password"]
        )

        assert verify_password(
            make_payload()["password"],
            user.password_hash,
        )

        assert not verify_password(
            make_payload()["password"].strip(),
            user.password_hash,
        )


def test_register_duplicate_email_case_insensitive(client) -> None:
    first_response = client.post(
        "/auth/register",
        json=make_payload(),
    )

    assert first_response.status_code == 201

    payload = make_payload()
    payload["email"] = "DAY23.TEST@example.com"

    response = client.post(
        "/auth/register",
        json=payload,
    )

    assert response.status_code == 409

    assert (
        response.json()["error_code"]
        == "EMAIL_ALREADY_REGISTERED"
    )


def test_unique_constraint_handles_race(
    client,
    monkeypatch,
) -> None:
    first_response = client.post(
        "/auth/register",
        json=make_payload(),
    )

    assert first_response.status_code == 201

    monkeypatch.setattr(
        user_repository,
        "get_user_by_email_case_insensitive",
        lambda db, email: None,
    )

    response = client.post(
        "/auth/register",
        json=make_payload(),
    )

    assert response.status_code == 409

    assert (
        response.json()["error_code"]
        == "EMAIL_ALREADY_REGISTERED"
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("email", "not-an-email"),
        ("display_name", "   "),
        ("display_name", "a" * 101),
        ("password", "x7Z"),
        ("password", "        "),
        ("password", "a" * 129),
    ],
)
def test_register_rejects_invalid_input(
    client,
    field,
    value,
) -> None:
    payload = make_payload()
    payload[field] = value

    response = client.post(
        "/auth/register",
        json=payload,
    )

    assert response.status_code == 422


def test_register_validation_errors_do_not_echo_password(
    client,
) -> None:
    payload = make_payload()
    payload["password"] = "x7Z"

    response = client.post(
        "/auth/register",
        json=payload,
    )

    assert response.status_code == 422

    assert "x7Z" not in response.text

    assert all(
        "input" not in error
        for error in response.json()["detail"]
    )


def test_database_failure_returns_safe_error(
    client,
    monkeypatch,
) -> None:
    def fail_lookup(db, email):
        raise SQLAlchemyError(
            "internal database detail"
        )

    monkeypatch.setattr(
        user_repository,
        "get_user_by_email_case_insensitive",
        fail_lookup,
    )

    response = client.post(
        "/auth/register",
        json=make_payload(),
    )

    assert response.status_code == 500

    assert (
        response.json()["error_code"]
        == "USER_REGISTER_FAILED"
    )

    assert (
        "internal database detail"
        not in response.text
    )


def test_other_route_keeps_validation_response(
    client,
) -> None:
    response = client.get(
        "/conversations?page=0"
    )

    assert response.status_code == 422
    assert "detail" in response.json()