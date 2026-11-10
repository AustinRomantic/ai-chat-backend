import logging

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import BizException
from app.core.security import hash_password
from app.models.user import User
from app.repositories import user_repository
from app.schemas.auth import RegisterRequest


logger = logging.getLogger(__name__)


def register_user(
    db: Session,
    payload: RegisterRequest,
) -> User:
    try:
        existing_user = (
            user_repository.get_user_by_email_case_insensitive(
                db=db,
                email=payload.email,
            )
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
            password_hash=hash_password(
                payload.password
            ),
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

        if (
            sqlstate == "23505"
            and constraint_name == "uq_users_email"
        ):
            raise BizException(
                message="该邮箱已注册",
                code=409,
                error_code="EMAIL_ALREADY_REGISTERED",
            ) from exc

        logger.error(
            "Register user integrity failure | "
            "sqlstate=%s | constraint=%s",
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