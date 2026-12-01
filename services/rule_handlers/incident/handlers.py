from abc import ABC
from typing import Any

import structlog

from ..rule_handler import RuleHandler
from domain.enums import (
    Department,
    LogLevel,
    NotificationPriority,
    NotificationTarget,
    ResponderTag,
    VTeamTag,
    WebHook,
)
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

    _DEFAULT_PRIMARY_FIELDS = {
        "Subject",
        "State",
        "Project",
        "Value",
        "Start Timestamp",
        "End Timestamp",
        "Severity",
    }

    _PRIORITY_MAPPING = {
        LogLevel.EMERGENCY: NotificationPriority.P1,
        LogLevel.ALERT: NotificationPriority.P1,
        LogLevel.CRITICAL: NotificationPriority.P1,
        LogLevel.ERROR: NotificationPriority.P2,
        LogLevel.WARNING: NotificationPriority.P3,
        LogLevel.NOTICE: NotificationPriority.P4,
        LogLevel.INFO: NotificationPriority.P4,
    }

    _VALID_TARGETS = {item.value for item in NotificationTarget}
    _VALID_WEBHOOKS = {item.value for item in WebHook}
    _VALID_DEPARTMENTS = {item.value for item in Department}

    def _get_user_labels(self, data: IncidentData) -> dict[str, Any]:
        if not isinstance(data.raw_data, dict):
            return {}
        user_labels = data.raw_data.get("policy_user_labels")
        return user_labels if isinstance(user_labels, dict) else {}

    def _get_default_message_parts(self, data: IncidentData) -> list[tuple[str, Any] | str]:
        parts: list[tuple[str, Any] | str] = []
        for key, getter in self._FIELD_DEFINITIONS:
            if value := getter(data):
                parts.append((key, value))
        return parts

    def _get_status_prefix(self, data: IncidentData) -> str:
        if data.state and data.state.upper() == "CLOSED":
            return "[RESOLVED]"
        return "[FIRING]"

    def _get_priority(self, data: IncidentData) -> NotificationPriority:
        if data.state and data.state.upper() == "CLOSED":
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
        user_labels = self._get_user_labels(data)
        if not user_labels:
            return False

        raw_label_vteam = user_labels.get("vteam")
        if not isinstance(raw_label_vteam, str) or not raw_label_vteam.strip():
            return False

        normalized_label_vteam = self._normalize_vteam(raw_label_vteam)
        if normalized_label_vteam == "all":
            return True

        actual_vteam = self._resolve_vteam_value(getattr(data, "vteam", None))
        if not actual_vteam:
            logger.debug(
                "can_handle_invalid_data_vteam",
                data_vteam=getattr(data, "vteam", None),
                vteam_from_label=raw_label_vteam,
                project_id=getattr(data, "project_id", None),
            )
            return False

        matched = normalized_label_vteam == self._normalize_vteam(actual_vteam)
        logger.debug(
            "can_handle_evaluated",
            vteam_from_label=normalized_label_vteam,
            actual_vteam=actual_vteam,
            project_id=getattr(data, "project_id", None),
            result=matched,
        )
        return matched

    def get_targets(self, data: IncidentData) -> list[NotificationTarget]:
        user_labels = self._get_user_labels(data)
        seen: set[NotificationTarget] = set()
        targets: list[NotificationTarget] = []

        for key, value in user_labels.items():
            if "target" in key and isinstance(value, str):
                cleaned = value.strip()
                if cleaned in self._VALID_TARGETS:
                    target = NotificationTarget(cleaned)
                    if target not in seen:
                        seen.add(target)
                        targets.append(target)

        return targets if targets else [NotificationTarget.GOOGLE_CHAT]

    def get_webhook_url(self, data: IncidentData) -> WebHook | None:
        user_labels = self._get_user_labels(data)
        webhook = user_labels.get("webhook")
        if isinstance(webhook, str):
            cleaned = webhook.strip()
            if cleaned in self._VALID_WEBHOOKS:
                return WebHook(cleaned)
        return None

    def get_tags(self, data: IncidentData) -> list[str]:
        user_labels = self._get_user_labels(data)
        seen: set[str] = set()
        tags: list[str] = []

        for key, value in user_labels.items():
            if "group" in key and isinstance(value, str):
                cleaned = value.strip()
                if cleaned in self._VALID_DEPARTMENTS:
                    tag = ResponderTag[Department(cleaned).name].value
                    if tag not in seen:
                        seen.add(tag)
                        tags.append(tag)

        vteam_value = self._resolve_vteam_value(getattr(data, "vteam", None))
        if vteam_value and vteam_value not in seen:
            seen.add(vteam_value)
            tags.append(vteam_value)

        return tags

    def get_title(self, data: IncidentData) -> str:
        title_prefix = self._get_status_prefix(data)
        return f"{title_prefix} {data.policy_name}"

    def get_alias(self, data: IncidentData) -> str | None:
        return None

    def get_links(self, data: IncidentData) -> list[tuple[str, str]]:
        links: list[tuple[str, str]] = []
        if data.url:
            links.append(("URL", data.url))
        return links

    def build_notifications(self, data: IncidentData) -> list[Notification]:
        all_parts = self._get_default_message_parts(data)
        primary_parts = [
            p for p in all_parts if isinstance(p, tuple) and p[0] in self._DEFAULT_PRIMARY_FIELDS
        ]
        secondary_parts = [p for p in all_parts if p not in primary_parts]

        return [
            Notification(
                title=self.get_title(data),
                targets=self.get_targets(data),
                primary_parts=primary_parts,
                secondary_parts=secondary_parts,
                links=self.get_links(data),
                priority=self._get_priority(data),
                tags=self.get_tags(data),
                alias=self.get_alias(data),
                metadata=data.raw_data,
                webhook=self.get_webhook_url(data),
            )
        ]