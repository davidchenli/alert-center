from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from domain.enums import Environment, LogLevel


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
    telegram_bot_token: str | None = "9269499208:AAEtXiZJEqNyztxv2sH6hem0ksC0MrpfyZU"
    telegram_chat_id: str | None = "-5255370145"
    jsm_api_key: str | None = None
    google_chat_webhook_url: str | None = None

    # PubSub
    pubsub_max_messages: int = Field(1, ge=1)

    pubsub_ack_deadline_seconds: int = Field(60)
    pubsub_pull_interval_seconds: int = Field(5)

    def __init__(self):
        super().__init__()


