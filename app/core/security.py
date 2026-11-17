import uuid
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

password_hasher = PasswordHash.recommended()


def hash_password(plain_password: str) -> str:
    return password_hasher.hash(plain_password)


def verify_password(
    plain_password: str,
    hashed_password: str | None,
) -> bool:
    if not hashed_password:
        return False

    return password_hasher.verify(plain_password, hashed_password)


def create_access_token(
    user_id: uuid.UUID,
    secret_key: str,
    expires_minutes: int = 30,
) -> str:
    if expires_minutes <= 0:
        raise ValueError("Token 有效期必须大于 0 分钟")

    payload = {
        "sub": str(user_id),
        "exp": (datetime.now(timezone.utc) + timedelta(minutes=expires_minutes)),
    }

    return jwt.encode(
        payload,
        secret_key,
        algorithm="HS256",
    )
