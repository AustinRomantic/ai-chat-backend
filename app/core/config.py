from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = Field(default="AI Chat Backend", alias="APP_NAME")
    app_env: str = Field(default="dev", alias="APP_ENV")
    app_version: str = Field(default="0.3.0", alias="APP_VERSION")
    debug: bool = Field(default=True, alias="DEBUG")

    llm_provider: str = Field(default="deepseek", alias="LLM_PROVIDER")
    llm_base_url: str = Field(default="https://api.deepseek.com", alias="LLM_BASE_URL")
    llm_api_key: str = Field(default="", alias="LLM_API_KEY")
    llm_model: str = Field(default="deepseek-v4-flash", alias="LLM_MODEL")
    llm_timeout: int | float = Field(default=60, alias="LLM_TIMEOUT")
    llm_max_retries: int = Field(default=2, alias="LLM_MAX_RETRIES")
    llm_retry_interval: float = Field(default=1.0, alias="LLM_RETRY_INTERVAL")

    database_url: str = Field(alias="DATABASE_URL")
    db_echo: bool = Field(default=False, alias="DB_ECHO")
    # SecretStr 让配置对象在普通打印时遮蔽密钥。
    jwt_secret_key: SecretStr = Field(
        alias="JWT_SECRET_KEY",
        min_length=32,
    )

    dev_user_email: str = Field(default="dev@ai-chat.local", alias="DEV_USER_EMAIL")
    dev_user_display_name: str = Field(default="Development User", alias="DEV_USER_DISPLAY_NAME")
    dev_user_email: str = Field(
        default="dev@ai-chat.local",
        alias="DEV_USER_EMAIL",
    )
    dev_user_display_name: str = Field(
        default="开发用户",
        alias="DEV_USER_DISPLAY_NAME",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()