from .base import BaseIncidentHandler
from domain.enums import NotificationTarget
from domain.models import IncidentData, BaseData, Notification


class DefaultIncidentHandler(BaseIncidentHandler):
    target_rule_names = []

    summary_extract_patterns = {
        "Threshold": r"threshold of ([\d.]+)",
    }

    def can_handle(self, data: BaseData) -> bool:
        return True

    def build_notifications(self, data: IncidentData) -> list[Notification]:
        title = self._get_status_prefix(data) + f" {data.rule_name}"
        priority = self._get_priority(data)
        parts = self._get_default_message_parts(data)
        # targets = [n for n in NotificationTarget]
        # targets = [NotificationTarget.TELEGRAM]
        targets = []
        return [Notification(
            title=title,
            targets=targets,
            priority=priority,
            primary_parts=parts,
            metadata=data.raw_data
        )]
