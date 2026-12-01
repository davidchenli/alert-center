from typing import Any

import requests
import structlog

from .notifier import Notifier
from common.config import Settings
from domain.enums import NotificationPriority, NotificationTarget, WebHookURL
from domain.models import Notification

logger = structlog.get_logger()


class GoogleChatNotifier(Notifier):

    def __init__(self, settings: Settings):
        self._webhook_url = WebHookURL[settings.google_chat_webhook_url].value

        self._priority_map = {
            NotificationPriority.P1: {
                "text": "P1 - Critical",
            },
            NotificationPriority.P2: {
                "text": "P2 - Error",
            },
            NotificationPriority.P3: {
                "text": "P3 - Warning"
            },
            NotificationPriority.P4: {"text": "P4 - Info"}
        }

        self._priority_emoji = {
            NotificationPriority.P1: "🔴",
            NotificationPriority.P2: "🟠",
            NotificationPriority.P3: "🟡",
            NotificationPriority.P4: "🟢",
        }

        logger.info("Google Chat adapter initialized")

    @property
    def target_type(self) -> NotificationTarget:
        return NotificationTarget.GOOGLE_CHAT

    @staticmethod
    def _is_key_value_part(part: Any) -> bool:
        return isinstance(part, tuple) and len(part) == 2

    def _build_card_payload(self, notification: Notification) -> dict:
        sections = []
        buttons = []
        if notification.links:
            buttons = [{"text": f"Open {key}", "onClick": {"openLink": {"url": value}}} for key, value in
                       notification.links]
        used_key = set()
        emoji = self._priority_emoji.get(notification.priority)

        header = {"title": f'''{emoji} {notification.title}'''}
        priority_info = self._priority_map.get(notification.priority)
        if priority_info:
            priority_widget = {
                "decoratedText": {
                    "text": f"<b>Priority:</b> {priority_info['text']}"
                }
            }
            sections.append({"widgets": [priority_widget]})

        primary_widgets = self._build_widgets_from_parts(notification.primary_parts, used_key)
        if primary_widgets:
            sections.append({"widgets": primary_widgets})

        secondary_widgets = self._build_widgets_from_parts(notification.secondary_parts, used_key)
        if secondary_widgets:
            sections.append(
                {
                    "header": "More Details",
                    "collapsible": True,
                    "widgets": secondary_widgets,
                }
            )

        if buttons:
            sections.append({"widgets": [{"buttonList": {"buttons": buttons}}]})

        if notification.tags:
            chips = self._build_chips_from_tags(notification)
            sections.append(
                {"widgets": [{"chipList": {"layout": "WRAPPED", "chips": chips}}]}
            )

        card = {"header": header, "sections": sections}
        return {"cardsV2": [{"card": card}]}

    def _build_widgets_from_parts(self, parts: list[Any], consumed_keys: set[str]) -> list[dict]:
        widgets = []
        for part in parts:
            if self._is_key_value_part(part):
                key, value = part
                if not value or key in consumed_keys:
                    continue

                if isinstance(value, str) and value.strip().startswith("<pre>"):
                    message_text = value.replace(' class="language-json"', '')
                    widgets.append(
                        {
                            "textParagraph": {"text": message_text}
                        }
                    )
                else:
                    widgets.append(
                        {
                            "decoratedText": {
                                "text": f"<b>{key}:</b> {value}",
                                "wrapText": True,
                            }
                        }
                    )
            elif isinstance(part, str):
                widgets.append(
                    {
                        "textParagraph": {"text": part}
                    }
                )
        return widgets

    @staticmethod
    def _build_chips_from_tags(notification: Notification) -> list[dict]:
        chips = []
        for tag in notification.tags:
            chips.append({
                "label": tag,
                "icon": {"knownIcon": "bookmark"}
            })
        return chips

    def send(self, notification: Notification) -> bool:
        try:

            send_url = self._webhook_url

            webhook = notification.webhook
            if webhook:
                send_url = WebHookURL[webhook.name].value
            payload = self._build_card_payload(notification)
            response = requests.post(
                url=send_url,
                json=payload,
                timeout=10.0,
            )
            if response.status_code == 200:
                logger.info("Google Chat notification sent successfully")
                return True
            else:
                logger.error(
                    "Failed to send Google Chat notification",
                    status_code=response.status_code,
                    response=response.text,
                )
                return False
        except Exception as e:
            logger.exception("Error sending Google Chat notification", error=str(e))
            return False
