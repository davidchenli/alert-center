from abc import ABC
from typing import Any
from urllib.parse import quote

import structlog

from common.config import Settings
from domain.enums import (
    Department,
    LogLevel,
    NotificationPriority,
    NotificationTarget,
    ResponderTag,
    VTeamTag,
    WebHook,
)
from domain.models import LogData, Notification
from services.rule_handlers import RuleHandler

logger = structlog.get_logger(__name__)

_SEVERITY_ORDER: dict[LogLevel, int] = {
    LogLevel.INFO: 1,
    LogLevel.NOTICE: 2,
    LogLevel.WARNING: 3,
    LogLevel.ERROR: 4,
    LogLevel.CRITICAL: 5,
    LogLevel.ALERT: 6,
    LogLevel.EMERGENCY: 7,
}


def get_value_from_path(data: dict[str, Any] | None, path: str) -> Any:
    if not isinstance(data, dict) or not path:
        return None
    current_level: Any = data
    for key in path.split("."):
        if isinstance(current_level, dict):
            current_level = current_level.get(key)
        else:
            return None
    return current_level


class BaseLogHandler(RuleHandler, ABC):
    _MAX_DETAIL_LENGTH = 2000

    _CORE_FIELDS = [
        ("Severity", lambda data: data.severity.value if data.severity else None),
        (
            "Timestamp",
            lambda data: (
                data.timestamp.isoformat()
                if hasattr(data.timestamp, "isoformat")
                else (str(data.timestamp) if data.timestamp else None)
            ),
        ),
        ("Project", lambda data: data.project),
    ]

    priority_mapping = {
        LogLevel.EMERGENCY: NotificationPriority.P1,
        LogLevel.ALERT: NotificationPriority.P1,
        LogLevel.CRITICAL: NotificationPriority.P1,
        LogLevel.ERROR: NotificationPriority.P2,
        LogLevel.WARNING: NotificationPriority.P3,
        LogLevel.NOTICE: NotificationPriority.P4,
        LogLevel.INFO: NotificationPriority.P4,
    }

    settings = Settings()

    @staticmethod
    def _raw(data: LogData) -> dict[str, Any]:
        return data.raw_data if isinstance(data.raw_data, dict) else {}

    @classmethod
    def _json_payload(cls, data: LogData) -> dict[str, Any]:
        payload = cls._raw(data).get("jsonPayload")
        return payload if isinstance(payload, dict) else {}

    @classmethod
    def _proto_payload(cls, data: LogData) -> dict[str, Any]:
        payload = cls._raw(data).get("protoPayload")
        return payload if isinstance(payload, dict) else {}

    @classmethod
    def _text_payload(cls, data: LogData) -> str:
        raw_text = cls._raw(data).get("textPayload")
        if raw_text is not None:
            return str(raw_text)
        return data.message or ""

    @classmethod
    def _resource_type(cls, data: LogData) -> str:
        if isinstance(data.resource, dict) and data.resource.get("type"):
            return str(data.resource["type"])
        raw_res = cls._raw(data).get("resource")
        if isinstance(raw_res, dict) and raw_res.get("type"):
            return str(raw_res["type"])
        return ""

    @classmethod
    def _severity_at_least(cls, data: LogData, min_level_name: str) -> bool:
        try:
            min_level = LogLevel(min_level_name.upper())
        except ValueError:
            return False
        return _SEVERITY_ORDER.get(data.severity, 0) >= _SEVERITY_ORDER.get(min_level, 999)

    @classmethod
    def _truncate_detail(cls, detail: str) -> str:
        if len(detail) > cls._MAX_DETAIL_LENGTH:
            return (
                detail[: cls._MAX_DETAIL_LENGTH]
                + "\n... (truncated, view full log in GCP)"
            )
        return detail

    @classmethod
    def _extract_error_message(cls, data: LogData) -> str:
        json_msg = cls._json_payload(data).get("message")
        if json_msg is not None and str(json_msg).strip():
            return str(json_msg).strip()

        raw_text = cls._raw(data).get("textPayload")
        if raw_text is not None and str(raw_text).strip():
            return str(raw_text).strip()

        if data.message and str(data.message).strip():
            return str(data.message).strip()

        return ""

    def _get_label(self, data: LogData, *keys: str, default: str = "unknown") -> str:
        labels = dict(data.labels) if isinstance(data.labels, dict) else {}
        json_payload = self._json_payload(data)
        for key in keys:
            val = labels.get(key)
            if val is not None and str(val).strip():
                return str(val)
            val = json_payload.get(key)
            if val is not None and str(val).strip():
                return str(val)
        return default

    def pre_check(self, data: LogData) -> bool:
        return True

    def can_handle(self, data: LogData) -> bool:
        return False

    def get_title(self, data: LogData) -> str:
        level = data.severity.value if data.severity else LogLevel.INFO.value
        name = data.log_name or self._resource_type(data) or "unknown-log"
        return f"Log Alert: [{level.upper()}] {name}"

    @property
    def primary_extract_map(self) -> list | None:
        return None

    def get_primary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        parts: list[tuple[str, Any] | str] = []
        for key, getter in self._CORE_FIELDS:
            if value := getter(data):
                parts.append((key, value))

        if self.primary_extract_map:
            for key, getter in self.primary_extract_map:
                if value := getter(data):
                    parts.append((key, value))

        elif data.message:
            parts.append(("Message", data.message))

        return parts

    def get_priority(self, data: LogData) -> NotificationPriority:
        return self.priority_mapping.get(data.severity, NotificationPriority.P4)

    def get_secondary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        parts: list[tuple[str, Any] | str] = []
        if data.rule_name:
            parts.append(("Rule Name", data.rule_name))
        if resource_type := self._resource_type(data):
            parts.append(("Resource", resource_type))

        labels = dict(data.labels) if isinstance(data.labels, dict) else {}
        for key, value in labels.items():
            parts.append((key, value))

        return parts

    def get_targets(self, data: LogData) -> list[NotificationTarget]:
        return [NotificationTarget.GOOGLE_CHAT]

    def get_tags(self, data: LogData) -> list:
        tags: list = [ResponderTag[Department.SRE.name].value]

        if isinstance(data.vteam, str) and data.vteam in VTeamTag.__members__:
            vteam_tag = VTeamTag[data.vteam].value
            if vteam_tag not in tags:
                tags.append(vteam_tag)
        return tags

    def _get_links(self, data: LogData) -> list[tuple[str, str]]:
        links: list[tuple[str, str]] = []
        project_id = data.project_id
        insert_id = data.insert_id
        raw_timestamp = self._raw(data).get("timestamp")

        if all([project_id, insert_id, raw_timestamp]):
            query = f'insertId="{insert_id}" AND timestamp="{raw_timestamp}"'
            query_encoded = quote(query)
            url = f"https://console.cloud.google.com/logs/query;query={query_encoded}?project={project_id}"
            links.append(("URL", url))

        return links

    def get_webhook_url(self, data: LogData) -> WebHook | None:
        return WebHook[self.settings.google_chat_webhook_url]

    def get_alias(self, data: LogData) -> str | None:
        return None

    def build_notifications(self, data: LogData) -> list[Notification]:
        if not isinstance(data, LogData) or not self.pre_check(data) or not self.can_handle(data):
            return []

        targets = self.get_targets(data)
        if not targets:
            return []

        return [
            Notification(
                title=self.get_title(data),
                priority=self.get_priority(data),
                targets=targets,
                primary_parts=self.get_primary_parts(data),
                secondary_parts=self.get_secondary_parts(data),
                links=self._get_links(data),
                tags=self.get_tags(data),
                alias=self.get_alias(data),
                metadata=data.raw_data,
                webhook=self.get_webhook_url(data),
            )
        ]