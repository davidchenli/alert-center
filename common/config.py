from typing import Any
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from domain.enums import Environment, LogLevel, WebHookURL

FULL_CERT_MONITOR_TARGETS = {
    "test": [
        {"product": "bbin-dev", "monitor_project_id": "gcp-20221207-004", "monitor_chat_target": "sre-test",
         "monitor_target_list": ["bbin-dev-kafka-ca-cert", "kafka-sys-user-cert", "data-report-user-bbin-dev-cert",
                                 "data-platform-read-bbin-dev-cert", "data-platform-bbin-dev-cert"]},
        {"product": "bbin-qa", "monitor_project_id": "gcp-20221207-003", "monitor_chat_target": "sre-test",
         "monitor_target_list": ["bbin-qa-kafka-ca-cert", "kafka-sys-user-cert", "data-report-user-bbin-qa-cert",
                                 "data-platform-read-bbin-qa-cert", "data-platform-bbin-qa-cert"]},
        {"product": "bbgp-qa", "monitor_project_id": "gcp-20220831-001", "monitor_chat_target": "sre-test",
         "monitor_target_list": ["bbgp-qa-kafka-ca-cert", "kafka-sys-user-cert", "data-report-user-bbgp-qa-cert",
                                 "data-platform-read-bbgp-qa-cert", "data-platform-bbgp-qa-cert"]},
        {"product": "xc-qa", "monitor_project_id": "xc-data-platform-qa", "monitor_chat_target": "sre-test",
         "monitor_target_list": ["xc-qa-kafka-ca-cert", "kafka-sys-user-cert", "data-platform-read-xc-qa-cert",
                                 "data-platform-xc-qa-cert"]},
        {"product": "midori-it", "monitor_project_id": "midori-bi-data-plat-it", "monitor_chat_target": "sre-test",
         "monitor_target_list": []},
    ],
    "staging": [
        {"product": "bbin-staging", "monitor_project_id": "gcp-20240131-018", "monitor_chat_target": "sre-test",
         "monitor_target_list": ["bbin-staging-kafka-ca-cert", "kafka-sys-user-cert",
                                 "data-report-user-bbin-staging-cert",
                                 "data-platform-read-bbin-staging-cert", "data-platform-bbin-staging-cert"]},
        {"product": "bbgp-staging", "monitor_project_id": "gcp-20240131-019", "monitor_chat_target": "sre-test",
         "monitor_target_list": ["bbgp-staging-kafka-ca-cert", "kafka-sys-user-cert",
                                 "data-report-user-bbgp-staging-cert",
                                 "data-platform-read-bbgp-staging-cert", "data-platform-bbgp-staging-cert"]},
        {"product": "midori-staging", "monitor_project_id": "midori-bi-data-plat-staging",
         "monitor_chat_target": "sre-test",
         "monitor_target_list": ["midori-staging-kafka-ca-cert", "kafka-sys-user-cert",
                                 "data-report-user-midori-staging-cert",
                                 "data-platform-read-midori-staging-cert", "data-platform-midori-staging-cert"]},
    ],
    "prod": [
        {"product": "bbin-prod", "monitor_project_id": "gcp-20221207-002", "monitor_chat_target": "sre-sr",
         "monitor_target_list": ["bbin-prod-kafka-ca-cert", "kafka-sys-user-cert", "data-report-user-bbin-prod-cert",
                                 "data-platform-read-bbin-prod-cert", "data-platform-bbin-prod-cert"]},
        {"product": "bbgp-prod", "monitor_project_id": "gcp-20220720-001", "monitor_chat_target": "sre-sr",
         "monitor_target_list": ["bbgp-prod-kafka-ca-cert", "kafka-sys-user-cert", "data-report-user-bbgp-prod-cert",
                                 "data-platform-read-bbgp-prod-cert", "data-platform-bbgp-prod-cert"]},
        {"product": "xc-prod", "monitor_project_id": "xc-data-platform-prod", "monitor_chat_target": "sre-sr",
         "monitor_target_list": ["xc-prod-kafka-ca-cert", "kafka-sys-user-cert",
                                 "data-platform-read-xc-prod-cert", "data-platform-xc-prod-cert"]},
        {"product": "midori-prod", "monitor_project_id": "ph-btg-bi", "monitor_chat_target": "sre-sr",
         "monitor_target_list": ["midori-prod-kafka-ca-cert", "kafka-sys-user-cert",
                                 "data-report-user-midori-prod-cert",
                                 "data-platform-read-midori-prod-cert", "data-platform-midori-prod-cert"]},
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
    def cert_monitor_target(self) -> list[dict[str, Any]]:
        env_key = self.env.value if hasattr(self.env, "value") else str(self.env)
        return FULL_CERT_MONITOR_TARGETS.get(env_key, [])
