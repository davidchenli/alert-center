import re
import time

import requests
import structlog

from .notifier import Notifier
from common.utils import format_notification_message
from domain.enums import NotificationPriority, NotificationTarget
from domain.models import Notification

logger = structlog.get_logger()


class TelegramNotifier(Notifier):
    _PRIORITY_EMOJI = {
        NotificationPriority.P1: "🔴",
        NotificationPriority.P2: "🟠",
        NotificationPriority.P3: "🟡",
        NotificationPriority.P4: "🟢",
    }

    def __init__(self, bot_token: str, chat_id: str):
        self._chat_id = chat_id
        self._base_url = f"https://api.telegram.org/bot{bot_token}"
        self._max_retries = 3
        self._initial_retry_delay = 1.0
        logger.info("Telegram adapter initialized")

    @property
    def target_type(self) -> NotificationTarget:
        return NotificationTarget.TELEGRAM

    def _format_message(self, notification: Notification) -> str:
        message_parts = []

        emoji = self._PRIORITY_EMOJI.get(notification.priority, "")
        header = f"{emoji} <b>{notification.title}</b>"
        message_parts.append(header)

        separator = "--------------------------------------------------"

        if notification.primary_parts:
            main_content = format_notification_message(notification.primary_parts, bold_keys=True)
            message_parts.append(separator)
            message_parts.append(main_content)

        if notification.links:
            url_lines = [f'<a href="{value}">{key}</a>' for key, value in notification.links]
            url_block = "<b>Links:</b> " + ", ".join(url_lines)
            message_parts.append(separator)
            message_parts.append(url_block)

        if notification.tags:
            final_tags = []
            for tag in notification.tags:
                if ":" in tag:
                    key, value = tag.split(":", 1)
                    clean_value = re.sub(r"[:-]", "_", value)
                    final_tags.append(f"{key.strip()}:#{clean_value}")
                else:
                    clean_tag = re.sub(r"[:-]", "_", tag)
                    final_tags.append(f"#{clean_tag}")
            tag_block = " ".join(final_tags)

            message_parts.append(separator)
            message_parts.append(tag_block)

        return "\n".join(message_parts).strip()

    def send(self, notification: Notification) -> bool:
        formatted_message = self._format_message(notification)
        payload = {
            "chat_id": self._chat_id,
            "text": formatted_message,
            "parse_mode": "HTML",
        }

        for attempt in range(self._max_retries):
            try:
                response = requests.post(
                    f"{self._base_url}/sendMessage",
                    json=payload,
                    timeout=10.0,
                )

                if response.status_code == 200:
                    logger.info("Telegram notification sent successfully", attempt=attempt + 1)
                    return True

                if response.status_code == 429 or response.status_code >= 500:
                    delay = self._initial_retry_delay * (2 ** attempt)
                    logger.warning(
                        "Failed to send Telegram notification, will retry...",
                        status_code=response.status_code,
                        attempt=attempt + 1,
                        max_attempts=self._max_retries,
                        delay=delay,
                        response=response.text,
                    )
                    time.sleep(delay)
                else:
                    logger.error(
                        "Failed to send Telegram notification due to client error, no retry.",
                        status_code=response.status_code,
                        response=response.text,
                    )
                    return False

            except requests.exceptions.RequestException as e:
                delay = self._initial_retry_delay * (2 ** attempt)
                logger.warning(
                    "Failed to send Telegram notification due to network error, will retry...",
                    error=str(e),
                    attempt=attempt + 1,
                    max_attempts=self._max_retries,
                    delay=delay,
                )
                time.sleep(delay)

        logger.error(
            "Failed to send Telegram notification after all retries.",
            max_attempts=self._max_retries
        )
        return False
