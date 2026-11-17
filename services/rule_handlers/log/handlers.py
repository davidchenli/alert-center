from abc import ABC
from typing import Any

import structlog

from services.rule_handlers import RuleHandler
from domain.enums import LogLevel, NotificationPriority, NotificationTarget, Department, ResponderTag, VTeamTag, \
    VTeamProject, WebHook
from domain.models import LogData, Notification

logger = structlog.get_logger(__name__)


class CustomErrorLogHandler(RuleHandler, ABC):
    _MAX_ERROR_DETAIL_LENGTH = 2000

    priority_mapping = {
        LogLevel.EMERGENCY: NotificationPriority.P1,
        LogLevel.ALERT: NotificationPriority.P1,
        LogLevel.CRITICAL: NotificationPriority.P1,
        LogLevel.ERROR: NotificationPriority.P2,
        LogLevel.WARNING: NotificationPriority.P3,
        LogLevel.NOTICE: NotificationPriority.P4,
        LogLevel.INFO: NotificationPriority.P4,
    }

    def can_handle(self, data: LogData) -> bool:
        return True

    def get_title(self, data: LogData) -> str:
        level = data.severity.value
        if not data.title:
            return f"[{level.upper()}] Error in {data.service}"
        else:
            return f"[{level.upper()}] {data.title}"

    def get_targets(self, data: LogData) -> list[NotificationTarget]:
        if data.payload.notification_targets:
            return data.payload.notification_targets
        else:
            return [NotificationTarget.GOOGLE_CHAT]

    def get_tags(self, data: LogData) -> list[str]:
        tags = data.payload.tags
        responders = data.payload.responders
        project_id = data.project_id

        valid_department_values = {item.value for item in Department}
        for value in responders:
            if value in valid_department_values and hasattr(ResponderTag, Department(value).name):
                tags.append(ResponderTag[Department(value).name].value)

        for item in VTeamProject:
            if project_id in item.value:
                tags.append(VTeamTag[item.name].value)
                break
        return tags

    def get_priority(self, data: LogData) -> NotificationPriority:
        return self.priority_mapping.get(data.severity, NotificationPriority.P4)

    def get_alias(self, data: LogData) -> str | None:
        return data.payload.alias

    def get_webhook_url(self, data: LogData) -> WebHook | None:
        return data.webhook

    def get_primary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        payload = data.payload
        parts = [
            ("Project", data.project),
            ("Service", data.service),
            ("Message", payload.message),
            ("Timestamp", data.timestamp),
        ]
        return parts

    def get_secondary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        log_details = data.payload.log.copy()
        parts = []

        if "error_detail" in log_details:
            detail = str(log_details.pop("error_detail"))
            if len(detail) > self._MAX_ERROR_DETAIL_LENGTH:
                detail = detail[:self._MAX_ERROR_DETAIL_LENGTH] + "\n... (truncated, view full log in GCP)"
            parts.append(("Detail", f"<pre><code>{detail}</code></pre>"))

        for key, value in log_details.items():
            parts.append((key.replace("_", " ").title(), value))

        return parts

    def build_notifications(self, data: LogData) -> list[Notification]:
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
            webhook=self.get_webhook_url(data)
        )

        return [notification]
