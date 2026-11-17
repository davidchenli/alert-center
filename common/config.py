from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from domain.enums import Environment, LogLevel, WebHookURL

FULL_CERT_MONITOR_TARGETS = {
    "test": [
        {"product": "bbin-dev", "monitor_project_id": "gcp-20221207-004", "monitor_chat_target": "sre-test"},
        {"product": "bbin-qa", "monitor_project_id": "gcp-20221207-003", "monitor_chat_target": "sre-test"},
        {"product": "bbgp-qa", "monitor_project_id": "gcp-20220831-001", "monitor_chat_target": "sre-test"},
        {"product": "xc-qa", "monitor_project_id": "xc-data-platform-qa", "monitor_chat_target": "sre-test"},
        {"product": "midori-it", "monitor_project_id": "midori-bi-data-plat-it", "monitor_chat_target": "sre-test"}
    ],
    "staging": [
        {"product": "bbin-staging", "monitor_project_id": "gcp-20240131-018", "monitor_chat_target": "sre-test"},
        {"product": "bbgp-staging", "monitor_project_id": "gcp-20240131-019", "monitor_chat_target": "sre-test"},
        {"product": "midori-staging", "monitor_project_id": "midori-bi-data-plat-staging",
         "monitor_chat_target": "sre-test"},
    ],
    "prod": [
        {"product": "bbin-prod", "monitor_project_id": "gcp-20221207-002", "monitor_chat_target": "sre-sr"},
        {"product": "bbgp-prod", "monitor_project_id": "gcp-20220720-001", "monitor_chat_target": "sre-sr"},
        {"product": "xc-prod", "monitor_project_id": "xc-data-platform-prod", "monitor_chat_target": "sre-sr"},
        {"product": "midori-prod", "monitor_project_id": "ph-btg-bi", "monitor_chat_target": "sre-sr"},
    ]
}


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
    google_chat_webhook_url: str | None = WebHookURL.SRE_TEST.value

    # PubSub
    pubsub_max_messages: int = Field(1, ge=1)

    def __init__(self):
        super().__init__()

    @property
    def cert_monitor_target(self):
        return FULL_CERT_MONITOR_TARGETS[self.env]
