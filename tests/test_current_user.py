from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt

from app.core.config import settings


def test_me_returns_authenticated_user(client) -> None:
    credentials = {
        "email": "day25-user@example.com",
        "password": "Day25-Practice!",
    }

    registered = client.post(
        "/auth/register",
        json={**credentials, "display_name": "Day 25 测试用户"},
    )
    assert registered.status_code == 201

    logged_in = client.post("/auth/login", json=credentials)
    assert logged_in.status_code == 200
    token = logged_in.json()["access_token"]

    response = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == registered.json()


def test_me_rejects_invalid_credentials(client) -> None:
    key = settings.jwt_secret_key.get_secret_value()
    now = datetime.now(timezone.utc)
    future = now + timedelta(minutes=10)
    sub = str(uuid4())

    cases = {
        "缺少请求头": None,
        "格式错误": "not-a-jwt",
        "签名错误": jwt.encode(
            {"sub": sub, "exp": future},
            "x" * 64,
            algorithm="HS256",
        ),
        "已过期": jwt.encode(
            {"sub": sub, "exp": now - timedelta(minutes=1)},
            key,
            algorithm="HS256",
        ),
        "缺少 sub": jwt.encode({"exp": future}, key, algorithm="HS256"),
        "缺少 exp": jwt.encode({"sub": sub}, key, algorithm="HS256"),
        "sub 不是 UUID": jwt.encode(
            {"sub": "invalid-uuid", "exp": future},
            key,
            algorithm="HS256",
        ),
        "用户不存在": jwt.encode(
            {"sub": sub, "exp": future},
            key,
            algorithm="HS256",
        ),
    }

    for label, token in cases.items():
        headers = {} if token is None else {"Authorization": f"Bearer {token}"}
        response = client.get("/auth/me", headers=headers)

        assert response.status_code == 401, label
        assert response.headers.get("www-authenticate") == "Bearer", label