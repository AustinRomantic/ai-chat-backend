import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.user import User


def get_user_by_email(
    db: Session,
    email: str,
) -> User | None:
    statement = select(User).where(
        User.email == email
    )

    return db.scalar(statement)


def create_user(
    db: Session,
    email: str,
    display_name: str,
    password_hash: str | None = None,
) -> User:
    user = User(
        email=email,
        display_name=display_name,
        password_hash=password_hash,
    )

    db.add(user)
    db.flush()
    db.refresh(user)

    return user


def get_user_by_email_case_insensitive(
    db: Session,
    email: str,
) -> User | None:
    statement = select(User).where(
        func.lower(User.email) == email.lower()
    )

    return db.scalar(statement)

def get_user_by_id(
    db: Session,
    user_id: uuid.UUID,
) -> User | None:
    return db.get(User, user_id)