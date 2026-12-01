from typing import Any

import structlog

from domain.enums import (
    Department,
    LogLevel,
    NotificationPriority,
    NotificationTarget,
    ResponderTag,
    VTeamTag,
    WebHook,
)
from domain.models import ApiData, Notification
from services.rule_handlers import RuleHandler

logger = structlog.get_logger(__name__)


class CustomErrorLogHandler(RuleHandler):
    _MAX_ERROR_DETAIL_LENGTH = 2000

    priority_mapping: dict[LogLevel, NotificationPriority] = {
        LogLevel.EMERGENCY: NotificationPriority.P1,
        LogLevel.ALERT: NotificationPriority.P1,
        LogLevel.CRITICAL: NotificationPriority.P1,
        LogLevel.ERROR: NotificationPriority.P2,
        LogLevel.WARNING: NotificationPriority.P3,
        LogLevel.NOTICE: NotificationPriority.P4,
        LogLevel.INFO: NotificationPriority.P4,
    }

    def can_handle(self, data: ApiData) -> bool:
        return isinstance(data, ApiData)

    def get_title(self, data: ApiData) -> str:
        level = data.severity.value if data.severity else LogLevel.INFO.value
        if data.title:
            return f"[{level.upper()}] {data.title}"
        service_name = data.service or "unknown-service"
        return f"[{level.upper()}] Error in {service_name}"

    def get_targets(self, data: ApiData) -> list[NotificationTarget]:
        payload = data.payload
        if payload and payload.notification_targets:
            return list(payload.notification_targets)
        return [NotificationTarget.GOOGLE_CHAT]

    def get_tags(self, data: ApiData) -> list[str]:
        payload = data.payload
        tags = list(payload.tags or []) if payload else []
        responders = list(payload.responders or []) if payload else []

        department_by_value = {item.value: item for item in Department}
        for responder in responders:
            department = department_by_value.get(responder)
            if department is not None and department.name in ResponderTag.__members__:
                responder_tag = ResponderTag[department.name].value
                if responder_tag not in tags:
                    tags.append(responder_tag)

        if data.vteam and data.vteam in VTeamTag.__members__:
            vteam_tag = VTeamTag[data.vteam].value
            if vteam_tag not in tags:
                tags.append(vteam_tag)

        return tags

    def get_priority(self, data: ApiData) -> NotificationPriority:
        return self.priority_mapping.get(data.severity, NotificationPriority.P4)

    def get_alias(self, data: ApiData) -> str | None:
        if data.payload is None:
            return None
        return data.payload.alias

    def get_webhook_url(self, data: ApiData) -> WebHook | None:
        return data.webhook

    def get_primary_parts(self, data: ApiData) -> list[tuple[str, Any] | str]:
        message = data.payload.message if data.payload is not None else ""
        return [
            ("Project", data.project),
            ("Service", data.service),
            ("Message", message),
            ("Timestamp", data.timestamp),
        ]

    def get_secondary_parts(self, data: ApiData) -> list[tuple[str, Any] | str]:
        if data.payload is None or not isinstance(data.payload.log, dict):
            return []

        log_details = dict(data.payload.log)
        parts: list[tuple[str, Any] | str] = []

        if "error_detail" in log_details and log_details["error_detail"] is not None:
            detail = str(log_details.pop("error_detail"))
            if len(detail) > self._MAX_ERROR_DETAIL_LENGTH:
                detail = (
                    detail[: self._MAX_ERROR_DETAIL_LENGTH]
                    + "\n... (truncated, view full log in GCP)"
                )
            parts.append(("Detail", f"<pre><code>{detail}</code></pre>"))

        for key, value in log_details.items():
            label = str(key).replace("_", " ").title()
            parts.append((label, value))

        return parts

    def build_notifications(self, data: ApiData) -> list[Notification]:
        if not isinstance(data, ApiData):
            logger.warning("Received non-ApiData in CustomErrorLogHandler", data_type=type(data).__name__)
            return []

        targets = self.get_targets(data)
        if not targets:
            return []

        notification = Notification(
            title=self.get_title(data),
            priority=self.get_priority(data),
            targets=targets,
            primary_parts=self.get_primary_parts(data),
            secondary_parts=self.get_secondary_parts(data),
            tags=self.get_tags(data),
            alias=self.get_alias(data),
            metadata=data.raw_data,
            webhook=self.get_webhook_url(data),
        )

        return [notification]