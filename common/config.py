from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from domain.enums import Environment, LogLevel, WebHookURL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    service: str = "SRE-監控告警"
    env: Environment = Field(..., min_length=1)
    log_level: LogLevel = Field(default=LogLevel.INFO, min_length=1)

    # GCP
    project_id: str = Field(..., min_length=1)
    subscription_id: str = Field(..., min_length=1)
    topic_id: str = Field(..., min_length=1)

    # Notification
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    jsm_api_key: str | None = None
    google_chat_webhook_url: str | None = WebHookURL.SRE.value

    # PubSub
    pubsub_max_messages: int = Field(1, ge=1)

    def __init__(self):
        super().__init__()
