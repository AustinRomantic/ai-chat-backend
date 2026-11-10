import uuid
from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)


class RegisterRequest(BaseModel):
    email: EmailStr = Field(
        max_length=255,
    )

    display_name: str = Field(
        min_length=1,
        max_length=100,
    )

    password: str = Field(
        min_length=8,
        max_length=128,
    )

    @field_validator(
        "email",
        "display_name",
        mode="before",
    )
    @classmethod
    def normalize_text_fields(
        cls,
        value: object,
        info,
    ) -> object:
        if isinstance(value, str):
            value = value.strip()

            if info.field_name == "email":
                value = value.lower()

        return value

    @field_validator("password")
    @classmethod
    def reject_blank_password(
        cls,
        value: str,
    ) -> str:
        if not value.strip():
            raise ValueError("密码不能全部为空格")

        return value


class UserResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
    )

    id: uuid.UUID
    email: str
    display_name: str
    created_at: datetime