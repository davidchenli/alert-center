from abc import ABC
from typing import Any

import structlog

from ..rule_handler import RuleHandler
from common.utils import extract_match, string_contains_ignore_case
from domain.enums import  Department,  LogLevel, NotificationPriority, RuleName, NotificationTarget, ResponderTag
from domain.models import IncidentData, Notification

logger = structlog.get_logger()


class BaseIncidentHandler(RuleHandler, ABC):


    _FIELD_DEFINITIONS = [
        ("Policy", lambda data: data.policy_name),
        ("Severity", lambda data: data.severity.value if data.severity else None),
        ("Project", lambda data: data.project),
        ("Summary", lambda data: data.summary),
        ("Value", lambda data: data.observed_value),
        ("State", lambda data: data.state),
        ("Documentation", lambda data: data.documentation),
        ("Start Timestamp", lambda data: data.start_timestamp.isoformat() if data.start_timestamp else None),
        ("End Timestamp", lambda data: data.end_timestamp.isoformat() if data.end_timestamp else None),
    ]

    _DEFAULT_PRIMARY_FIELDS = {"Policy", "Start Timestamp", "End Timestamp", "Project", "State", "Severity"}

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



class ConfigurableIncidentHandler(BaseIncidentHandler):
    target_rule_names: RuleName | list[RuleName]

    raw_title_override: str | None = None

    summary_extract_patterns: dict[str, str] = {}
    label_extract_map: dict[str, str] = {}
    extra_primary_fields: set[str] = set()

    def get_targets(self, data: IncidentData, extracted_data: dict) -> list[NotificationTarget]:
        return [n for n in NotificationTarget]

    def get_tags(self, data: IncidentData) -> list[str]:
        user_labels = data.raw_data.get("policy_user_labels") or {}
        if not isinstance(user_labels, dict):
            return []

        user_label_map = [item.value for item in Department]
        team_tag = [ResponderTag[Department(value).name].value for key, value in user_labels.items() if
                    "team" in key and value in user_label_map]
        return team_tag

    def get_title(self, data: IncidentData) -> str:
        title_prefix = self._get_status_prefix(data)
        title = self.raw_title_override or data.rule_name
        return f"{title_prefix} {title}"

    def get_alias(self, data: IncidentData) -> str | None:
        return None

    def can_handle(self, data: IncidentData) -> bool:
        if not data.rule_name:
            return False
        targets = self.target_rule_names if isinstance(self.target_rule_names, list) else [self.target_rule_names]
        return any(string_contains_ignore_case(target_name, data.rule_name) for target_name in targets)

    def build_notifications(self, data: IncidentData) -> list[Notification]:
        summary = data.summary or ""
        labels = data.resource.get("labels", {}) | data.labels

        extracted_data = {}
        for display_name, regex in self.summary_extract_patterns.items():
            if match_value := extract_match(regex, summary):
                extracted_data[display_name] = match_value
        for display_name, label_key in self.label_extract_map.items():
            if label_value := labels.get(label_key):
                extracted_data[display_name] = label_value

        all_parts = self._get_default_message_parts(data)

        current_part_keys = {part[0] for part in all_parts if isinstance(part, tuple)}
        for display_name, value in extracted_data.items():
            if display_name not in current_part_keys:
                all_parts.append((display_name, value))

        primary_field_keys = self._DEFAULT_PRIMARY_FIELDS | self.extra_primary_fields
        primary_parts = [p for p in all_parts if isinstance(p, tuple) and p[0] in primary_field_keys]
        secondary_parts = [p for p in all_parts if p not in primary_parts]

        return [Notification(
            title=self.get_title(data),
            targets= self.get_targets(data, extracted_data),
            primary_parts=primary_parts,
            secondary_parts=secondary_parts,
            priority=self._get_priority(data),
            tags=self.get_tags(data),
            alias=self.get_alias(data),
            metadata=data.raw_data
        )]
