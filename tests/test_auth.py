import uuid
import secrets

import pytest
import jwt
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timedelta, timezone

from app.core.security import verify_password
from app.db.session import SessionLocal
from app.models.user import User
from app.repositories import user_repository
from app.core.config import settings
from app.core.security import create_access_token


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
        user = db.scalar(select(User).where(User.id == uuid.UUID(body["id"])))

        assert user is not None
        assert user.password_hash is not None

        assert user.password_hash != make_payload()["password"]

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

    assert response.json()["error_code"] == "EMAIL_ALREADY_REGISTERED"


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

    assert response.json()["error_code"] == "EMAIL_ALREADY_REGISTERED"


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

    assert all("input" not in error for error in response.json()["detail"])


def test_database_failure_returns_safe_error(
    client,
    monkeypatch,
) -> None:
    def fail_lookup(db, email):
        raise SQLAlchemyError("internal database detail")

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

    assert response.json()["error_code"] == "USER_REGISTER_FAILED"

    assert "internal database detail" not in response.text


@pytest.mark.usefixtures("authenticate_client")
def test_other_route_keeps_validation_response(
    client,
) -> None:
    response = client.get("/conversations?page=0")

    assert response.status_code == 422
    assert "detail" in response.json()


def test_login_success_returns_token(client) -> None:
    # 先在测试数据库注册一个虚构用户
    register_response = client.post(
        "/auth/register",
        json={
            "email": "login-test@example.com",
            "display_name": "登录测试用户",
            "password": "Practice-123!",
        },
    )

    assert register_response.status_code == 201
    user_id = register_response.json()["id"]

    # 使用相同邮箱和密码登录
    login_response = client.post(
        "/auth/login",
        json={
            "email": "login-test@example.com",
            "password": "Practice-123!",
        },
    )

    assert login_response.status_code == 200

    body = login_response.json()

    assert body["token_type"] == "bearer"
    assert body["access_token"]

    # 验证签名和有效期，再比较用户 ID
    claims = jwt.decode(
        body["access_token"],
        settings.jwt_secret_key.get_secret_value(),
        algorithms=["HS256"],
        options={"require": ["sub", "exp"]},
    )

    assert claims["sub"] == user_id

    # 验证错误密码 401
    wrong_response = client.post(
        "/auth/login",
        json={
            "email": "login-test@example.com",
            "password": "Wrong-123!",
        },
    )
    assert wrong_response.status_code == 401


def test_login_validation_does_not_echo_password(client) -> None:
    response = client.post(
        "/auth/login",
        json={
            "email": "login-test@example.com",
            "password": "x7Z",
        },
    )

    assert response.status_code == 422
    assert "x7Z" not in response.text


def test_access_token_contains_user_id_and_expiration() -> None:
    secret = secrets.token_urlsafe(32)
    user_id = uuid.uuid4()

    token = create_access_token(
        user_id=user_id,
        secret_key=secret,
        expires_minutes=30,
    )

    claims = jwt.decode(
        token,
        secret,
        algorithms=["HS256"],
        options={
            "require": ["sub", "exp"],
        },
    )

    assert claims["sub"] == str(user_id)
    assert "exp" in claims


def test_access_token_rejects_wrong_signing_key() -> None:
    signing_key = secrets.token_urlsafe(32)
    wrong_key = secrets.token_urlsafe(32)

    token = create_access_token(
        user_id=uuid.uuid4(),
        secret_key=signing_key,
    )

    with pytest.raises(jwt.InvalidSignatureError):
        jwt.decode(
            token,
            wrong_key,
            algorithms=["HS256"],
            options={
                "require": ["sub", "exp"],
            },
        )


def test_expired_token_is_rejected() -> None:
    secret = secrets.token_urlsafe(32)

    # 直接构造一个已经过期的 Token。
    # 不使用 create_access_token，因为它不允许有效期小于等于 0。
    expired_token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "exp": (datetime.now(timezone.utc) - timedelta(minutes=1)),
        },
        secret,
        algorithm="HS256",
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        jwt.decode(
            expired_token,
            secret,
            algorithms=["HS256"],
            options={
                "require": ["sub", "exp"],
            },
        )


def test_access_token_requires_positive_expiration() -> None:
    secret = secrets.token_urlsafe(32)

    with pytest.raises(ValueError):
        create_access_token(
            user_id=uuid.uuid4(),
            secret_key=secret,
            expires_minutes=0,
        )


def test_login_unknown_user_returns_generic_error(client) -> None:
    response = client.post(
        "/auth/login",
        json={
            "email": "unknown-day24@example.com",
            "password": "Wrong-123!",
        },
    )

    assert response.status_code == 401

    assert response.json()["error_code"] == ("INVALID_CREDENTIALS")

    assert response.json()["message"] == ("邮箱或密码错误")
