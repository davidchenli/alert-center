import json

import structlog

from .message_parser import MessageParser
from .rule_handlers.rule_handler import RuleHandler

from repositories.notifications.notifier import Notifier
from repositories.notifications.telegram_notifier import TelegramNotifier

from common.config import Settings
from domain.enums import DataType, NotificationPriority, NotificationTarget
from domain.models import BaseData, Notification, PubSubMessage
from repositories.message_sources import PubSubMessageSource

logger = structlog.get_logger()


class ProcessMessage:
    def __init__(self,
                 message_source: PubSubMessageSource,
                 parser: MessageParser,
                 settings: Settings,
                 log_handlers: list[RuleHandler],
                 incident_handlers: list[RuleHandler],
                 api_handlers: list[RuleHandler],
                 notifier: Notifier
                 ):
        self._message_source = message_source
        self._parser = parser
        self._settings = settings
        self._handlers_map = {
            DataType.Log: log_handlers,
            DataType.Incident: incident_handlers,
            DataType.Api: api_handlers,
        }
        self._notifier = notifier

    def _find_handler(self, data: BaseData) -> RuleHandler | None:
        if not data.rule_name:
            logger.debug("Skipping due to invalid rule name", rule_name=data.rule_name)
            return None

        handlers = self._handlers_map.get(data.type)
        if not handlers:
            logger.error("Failed to find handler for data type", data=data)
            return None

        for handler in handlers:
            if handler.can_handle(data):
                return handler

        logger.warning("No specific handler found for rule name", rule_name=data.rule_name)
        return None

    def _send_fallback_notification(self, error: Exception, message: PubSubMessage) -> None:
        if not (self._settings.telegram_bot_token and self._settings.telegram_chat_id):
            logger.warning("Telegram fallback notifier not configured. Cannot send error alert.")
            return

        try:
            fallback_notifier = TelegramNotifier(
                bot_token=self._settings.telegram_bot_token,
                chat_id=self._settings.telegram_chat_id,
            )

            try:
                raw_message_str = json.dumps(message.data, indent=2, ensure_ascii=False)
            except Exception:
                raw_message_str = "Could not serialize raw message."

            error_notification = Notification(
                title="Audit Monitor Alert - Unhandled Processing Error",
                targets=[NotificationTarget.TELEGRAM],
                priority=NotificationPriority.P1,
                primary_parts=[
                    ("Service", self._settings.service),
                    ("Environment", self._settings.env.value),
                    ("Error Type", type(error).__name__),
                    ("Error Message", str(error)),
                    ("Raw Message", f"<pre><code>{raw_message_str}</code></pre>"),
                ]
            )

            fallback_notifier.send(error_notification)
            logger.info("Sent fallback notification for unhandled error.")
        except Exception as fallback_e:
            logger.critical(
                "Failed to send fallback notification.",
                fallback_error=str(fallback_e),
                original_error=str(error)
            )

    def _process_message(self, message: PubSubMessage) -> None:
        try:
            data = self._parser.parse(message.data)
            handler = self._find_handler(data)
            if not handler:
                return

            notifications = handler.handle(data)
            if notifications:
                for notification in notifications:
                    notification.tags.extend([
                        f"env:{self._settings.env.value.upper()}",
                        f"service:{self._settings.service}",
                    ])

                    success = self._notifier.send(notification)
                    if success:
                        logger.info(
                            "Notification sent successfully",
                            rule_name=notification.title,
                            targets=[t.value for t in notification.targets],
                        )
                    else:
                        logger.error("Failed to send notification", rule_name=notification.title)
            else:
                logger.debug("No notification required", rule_name=data.rule_name)
        except Exception as e:
            logger.exception("Error processing message", error=str(e), message_data=message.data)
            self._send_fallback_notification(e, message)
            raise

    def run(self) -> None:
        logger.info("Starting message processing...")
        self._message_source.start(self._process_message)

    def stop(self) -> None:
        logger.info("Stopping message processing...")
        self._message_source.stop()
