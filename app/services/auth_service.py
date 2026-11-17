import logging

from sqlalchemy import exc
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import BizException
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.repositories import user_repository
from app.schemas.auth import RegisterRequest, LoginRequest

from app.core.config import settings

logger = logging.getLogger(__name__)


def register_user(
    db: Session,
    payload: RegisterRequest,
) -> User:
    try:
        existing_user = user_repository.get_user_by_email_case_insensitive(
            db=db,
            email=payload.email,
        )

        if existing_user is not None:
            raise BizException(
                message="该邮箱已注册",
                code=409,
                error_code="EMAIL_ALREADY_REGISTERED",
            )

        user = user_repository.create_user(
            db=db,
            email=payload.email,
            display_name=payload.display_name,
            password_hash=hash_password(payload.password),
        )

        db.commit()
        db.refresh(user)

        return user

    except IntegrityError as exc:
        db.rollback()

        original_error = exc.orig

        sqlstate = getattr(
            original_error,
            "sqlstate",
            None,
        )

        diag = getattr(
            original_error,
            "diag",
            None,
        )

        constraint_name = getattr(
            diag,
            "constraint_name",
            None,
        )

        if sqlstate == "23505" and constraint_name == "uq_users_email":
            raise BizException(
                message="该邮箱已注册",
                code=409,
                error_code="EMAIL_ALREADY_REGISTERED",
            ) from exc

        logger.error(
            "Register user integrity failure | " "sqlstate=%s | constraint=%s",
            sqlstate,
            constraint_name,
        )

        raise BizException(
            message="注册失败，请稍后重试",
            code=500,
            error_code="USER_REGISTER_FAILED",
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()

        logger.error(
            "Register user database failure | error_type=%s",
            type(exc).__name__,
        )

        raise BizException(
            message="注册失败，请稍后重试",
            code=500,
            error_code="USER_REGISTER_FAILED",
        ) from exc


def authenticate_user(db: Session, payload: LoginRequest) -> User:
    try:
        user = user_repository.get_user_by_email_case_insensitive(
            db=db, email=payload.email
        )
    except SQLAlchemyError as exc:
        db.rollback()

        logger.error(
            "Authenticate user database failure | error_type=%s",
            type(exc).__name__,
        )

        raise BizException(
            message="登录暂时不可用，请稍后重试",
            code=500,
            error_code="LOGIN_FAILED",
        ) from exc

    if user is None or not verify_password(payload.password, user.password_hash):
        raise BizException(
            message="邮箱或密码错误",
            code=401,
            error_code="INVALID_CREDENTIALS",
        )
    return user

def login(
    db: Session,
    payload: LoginRequest,
) -> dict[str, str]:
    # 第一步：验证用户和密码
    user = authenticate_user(
        db=db,
        payload=payload,
    )

    # 第二步：验证通过后才签发 Token
    token = create_access_token(
        user_id=user.id,
        secret_key=settings.jwt_secret_key.get_secret_value(),
    )

    return {
        "access_token": token,
        "token_type": "bearer",
    }