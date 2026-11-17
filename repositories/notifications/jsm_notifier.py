import requests
import structlog

from .notifier import Notifier
from common.utils import format_notification_message
from domain.enums import NotificationPriority, NotificationTarget
from domain.models import Notification

logger = structlog.get_logger()


class JsmNotifier(Notifier):
    def __init__(self, api_key: str):
        self._api_key = api_key
        self._base_url = f"https://api.atlassian.com/jsm/ops/integration/v2/alerts"
        logger.info("JSM adapter initialized")

    @property
    def target_type(self) -> NotificationTarget:
        return NotificationTarget.JSM

    def send(self, notification: Notification) -> bool:
        if notification.priority not in (NotificationPriority.P1,
                                         NotificationPriority.P2,
                                         NotificationPriority.P3):
            return True

        try:
            description = format_notification_message(notification.primary_parts).strip()

            details = {}
            if notification.links:
                details.update({key: value for key, value in notification.links})

            for part in notification.secondary_parts:
                if isinstance(part, tuple) and len(part) == 2:
                    key, value = part
                    details[key.replace(" ", "_").lower()] = str(value)
                elif isinstance(part, str):
                    details[f"info_{len(details)}"] = part

            payload = {
                "message": notification.title,
                "description": description,
                "priority": notification.priority.value,
                "details": details,
            }
            if notification.tags:
                payload["tags"] = notification.tags

            if notification.alias:
                payload["alias"] = notification.alias

            headers = {
                "Authorization": f"GenieKey {self._api_key}",
                "Content-Type": "application/json",
            }

            response = requests.post(
                self._base_url,
                json=payload,
                headers=headers,
                timeout=10.0,
            )

            if response.status_code in [200, 201, 202]:
                logger.info("JSM alert created successfully")
                return True
            else:
                logger.error(
                    "Failed to create JSM alert",
                    status_code=response.status_code,
                    response=response.text,
                )
                return False
        except Exception as e:
            logger.exception("Error sending JSM alert", error=str(e))
            return False
