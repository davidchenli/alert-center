from abc import ABC
from typing import Any

import structlog

from ..rule_handler import RuleHandler
from domain.enums import Department, LogLevel, NotificationPriority, NotificationTarget, ResponderTag, VTeamTag,  WebHook
from domain.models import IncidentData, Notification

logger = structlog.get_logger()


class DefaultIncidentHandler(RuleHandler, ABC):
    _FIELD_DEFINITIONS = [
        ("State", lambda data: data.state),
        ("Project", lambda data: data.project),
        ("Subject", lambda data: data.subject),
        ("Value", lambda data: data.observed_value),
        ("Start Timestamp", lambda data: data.start_timestamp.isoformat() if data.start_timestamp else None),
        ("End Timestamp", lambda data: data.end_timestamp.isoformat() if data.end_timestamp else None),
        ("Severity", lambda data: data.severity.value if data.severity else None),
        ("Documentation", lambda data: data.documentation),
    ]

    _DEFAULT_PRIMARY_FIELDS = {"Subject", "State", "Project", "Value", "Start Timestamp", "End Timestamp", "Severity"}

    _PRIORITY_MAPPING = {
        LogLevel.EMERGENCY: NotificationPriority.P1,
        LogLevel.ALERT: NotificationPriority.P1,
        LogLevel.CRITICAL: NotificationPriority.P1,
        LogLevel.ERROR: NotificationPriority.P2,
        LogLevel.WARNING: NotificationPriority.P3,
        LogLevel.NOTICE: NotificationPriority.P4,
        LogLevel.INFO: NotificationPriority.P4,
    }

    def _get_default_message_parts(self, data: IncidentData) -> list[tuple[str, Any] | str]:
        parts = []
        for key, getter in self._FIELD_DEFINITIONS:
            if value := getter(data):
                parts.append((key, value))

        return parts

    def _get_status_prefix(self, data: IncidentData) -> str:
        if data.state and data.state.upper() == 'CLOSED':
            return "[RESOLVED]"
        return "[FIRING]"

    def _get_priority(self, data: IncidentData) -> NotificationPriority:
        if data.state and data.state.upper() == 'CLOSED':
            return NotificationPriority.P4
        return self._PRIORITY_MAPPING.get(data.severity, NotificationPriority.P3)

    def _normalize_vteam(self, raw: str | None) -> str:
        if not raw:
            return ""
        return raw.strip().upper().replace("_", "-")

    def _resolve_vteam_value(self, raw_vteam: str | None) -> str | None:
        if not raw_vteam:
            return None
        normalized = self._normalize_vteam(raw_vteam)

        for member in VTeamTag:
            if self._normalize_vteam(member.value) == normalized:
                return member.value

        name_key = raw_vteam.strip().upper().replace("-", "_")
        if name_key in VTeamTag.__members__:
            return VTeamTag[name_key].value

        return None

    def can_handle(self, data: IncidentData) -> bool:
        if not data.raw_data:
            return False
        user_labels = data.raw_data.get("policy_user_labels")
        if not isinstance(user_labels, dict):
            return False

        vteam_value = user_labels.get("vteam")
        if not vteam_value:
            return False

        actual_vteam = self._resolve_vteam_value(getattr(data, "vteam", None))
        if not actual_vteam:
            logger.warning(
                "DEBUG_CAN_HANDLE_INVALID_DATA_VTEAM",
                data_vteam=getattr(data, "vteam", None),
                vteam_from_label=vteam_value,
                project_id=getattr(data, "project_id", None),
            )
            return False

        normalized_label_vteam = self._normalize_vteam(vteam_value)
        normalized_actual_vteam = self._normalize_vteam(actual_vteam)
        matched = normalized_label_vteam == normalized_actual_vteam

        logger.warning(
            "DEBUG_CAN_HANDLE",
            vteam_from_label=normalized_label_vteam,
            actual_vteam=actual_vteam,
            project_id=getattr(data, "project_id", None),
            result=matched,
        )
        return matched

    def get_targets(self, data: IncidentData) -> list[NotificationTarget]:
        user_labels = data.raw_data.get("policy_user_labels") or {}
        notification_map = [item.value for item in NotificationTarget]
        targets = [NotificationTarget(value) for key, value in user_labels.items() if
                   "target" in key and value in notification_map]
        if targets:
            return targets
        else:
            return [NotificationTarget.GOOGLE_CHAT]

    def get_webhook_url(self, data: IncidentData) -> WebHook | None:
        user_labels = data.raw_data.get("policy_user_labels") or {}
        webhook = user_labels.get("webhook")
        webhook_map = [item.value for item in WebHook]

        if webhook in webhook_map:
            return WebHook(webhook)
        return None

    def get_tags(self, data: IncidentData) -> list[str]:
        raw_data = data.raw_data if isinstance(data.raw_data, dict) else {}
        user_labels = raw_data.get("policy_user_labels") or {}
        if not isinstance(user_labels, dict):
            return []

        user_label_map = [item.value for item in Department]
        tags = [
            ResponderTag[Department(value).name].value
            for key, value in user_labels.items()
            if "group" in key and value in user_label_map
        ]
        vteam_value = self._resolve_vteam_value(getattr(data, "vteam", None))
        if vteam_value:
            tags.append(vteam_value)
        return tags

    def get_title(self, data: IncidentData) -> str:
        title_prefix = self._get_status_prefix(data)
        title = data.policy_name
        return f"{title_prefix} {title}"

    def get_alias(self, data: IncidentData) -> str | None:
        return None

    def get_links(self, data: IncidentData) -> list[tuple[str, str]]:
        links = []
        if data.url:
            links.append(("URL", data.url))
        return links

    def build_notifications(self, data: IncidentData) -> list[Notification]:

        all_parts = self._get_default_message_parts(data)
        primary_field_keys = self._DEFAULT_PRIMARY_FIELDS
        primary_parts = [p for p in all_parts if isinstance(p, tuple) and p[0] in primary_field_keys]
        secondary_parts = [p for p in all_parts if p not in primary_parts]
        return [Notification(
            title=self.get_title(data),
            targets=self.get_targets(data),
            primary_parts=primary_parts,
            secondary_parts=secondary_parts,
            links=self.get_links(data),
            priority=self._get_priority(data),
            tags=self.get_tags(data),
            alias=self.get_alias(data),
            metadata=data.raw_data,
            webhook=self.get_webhook_url(data)
        )]
