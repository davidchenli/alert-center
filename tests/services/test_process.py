import unittest
from unittest.mock import Mock, patch

from domain.enums import Environment, LogLevel
from domain.models import ApiData, CustomPayload, IncidentData, Notification, PubSubMessage
from services.process import ProcessMessage


class TestProcessMessage(unittest.TestCase):

    def setUp(self):
        self.mock_message_source = Mock()
        self.mock_parser = Mock()
        self.mock_settings = Mock()
        self.mock_settings.platform = "test-platform"
        self.mock_settings.env = Environment.TEST
        self.mock_settings.service = "test-service"
        self.mock_settings.telegram_bot_token = "fake-token"
        self.mock_settings.telegram_chat_id = "fake-chat-id"

        self.mock_incident_handler = Mock()
        self.mock_log_handler = Mock()
        self.mock_api_handler = Mock()
        self.mock_notifier = Mock()

        self.process_message_use_case = ProcessMessage(
            message_source=self.mock_message_source,
            parser=self.mock_parser,
            settings=self.mock_settings,
            log_handlers=[self.mock_log_handler],
            incident_handlers=[self.mock_incident_handler],
            api_handlers=[self.mock_api_handler],
            notifier=self.mock_notifier,
        )

    def test_process_incident_message_successfully(self):
        pubsub_message = PubSubMessage(ack_id="1", data={"incident": {}}, publish_time=Mock())
        incident_data = IncidentData(
            raw_data={},
            project="p",
            project_id="pid",
            vteam=None,
            severity=LogLevel.ERROR,
            resource={},
            labels={},
            policy_name="test_policy",
            state="open",
            summary="s",
            start_timestamp=None,
            end_timestamp=None,
            url=None,
            subject=None,
            documentation=None,
            observed_value=None,
        )
        notification = Notification(title="Test Notification", targets=[])

        self.mock_parser.parse.return_value = incident_data
        self.mock_incident_handler.can_handle.return_value = True
        self.mock_incident_handler.handle.return_value = [notification]
        self.mock_notifier.send.return_value = True

        self.process_message_use_case._process_message(pubsub_message)

        self.mock_parser.parse.assert_called_once_with(pubsub_message.data)
        self.mock_incident_handler.can_handle.assert_called_once_with(incident_data)
        self.mock_incident_handler.handle.assert_called_once_with(incident_data)

        self.assertIn("env:TEST", notification.tags)
        self.assertIn("service:test-service", notification.tags)

        self.mock_notifier.send.assert_called_once_with(notification)

    def test_process_log_message_successfully(self):
        pubsub_message = PubSubMessage(ack_id="1", data={"log": {}}, publish_time=Mock())
        log_data = ApiData(
            raw_data={},
            project="p",
            project_id="pid",
            vteam=None,
            severity=LogLevel.INFO,
            resource={},
            labels={},
            service="test_log_service",
            payload=CustomPayload(message="test message"),
            timestamp="2026-10-30T00:00:00Z",
        )
        notification = Notification(title="Test Log Notification", targets=[])

        self.mock_parser.parse.return_value = log_data
        self.mock_api_handler.can_handle.return_value = True
        self.mock_api_handler.handle.return_value = [notification]
        self.mock_notifier.send.return_value = True

        self.process_message_use_case._process_message(pubsub_message)

        self.mock_parser.parse.assert_called_once_with(pubsub_message.data)
        self.mock_api_handler.can_handle.assert_called_once_with(log_data)
        self.mock_api_handler.handle.assert_called_once_with(log_data)
        self.mock_notifier.send.assert_called_once_with(notification)

    def test_no_handler_found(self):
        pubsub_message = PubSubMessage(ack_id="1", data={"incident": {}}, publish_time=Mock())
        incident_data = IncidentData(
            raw_data={},
            project="p",
            project_id="pid",
            vteam=None,
            severity=LogLevel.ERROR,
            resource={},
            labels={},
            policy_name="unhandled_policy",
            state="open",
            summary="s",
            start_timestamp=None,
            end_timestamp=None,
            url=None,
            subject=None,
            documentation=None,
            observed_value=None,
        )

        self.mock_parser.parse.return_value = incident_data
        self.mock_incident_handler.can_handle.return_value = False

        self.process_message_use_case._process_message(pubsub_message)

        self.mock_parser.parse.assert_called_once_with(pubsub_message.data)
        self.mock_incident_handler.can_handle.assert_called_once_with(incident_data)
        self.mock_incident_handler.handle.assert_not_called()
        self.mock_notifier.send.assert_not_called()

    @patch("services.process.TelegramNotifier")
    def test_processing_error_sends_fallback_notification(self, mock_telegram_notifier):
        pubsub_message = PubSubMessage(ack_id="1", data={"incident": {}}, publish_time=Mock())
        error = Exception("Parsing failed")
        self.mock_parser.parse.side_effect = error

        mock_fallback_notifier_instance = Mock()
        mock_telegram_notifier.return_value = mock_fallback_notifier_instance

        self.process_message_use_case._process_message(pubsub_message)

        mock_telegram_notifier.assert_called_once_with(
            bot_token=self.mock_settings.telegram_bot_token,
            chat_id=self.mock_settings.telegram_chat_id,
        )
        mock_fallback_notifier_instance.send.assert_called_once()
        fallback_notification = mock_fallback_notifier_instance.send.call_args[0][0]
        self.assertEqual(fallback_notification.title, "Audit Monitor Alert - Unhandled Processing Error")
        self.assertIn(("Error Message", "Parsing failed"), fallback_notification.primary_parts)

    @patch("services.process.logger")
    @patch("services.process.TelegramNotifier")
    def test_fallback_notification_not_sent_if_no_config(self, mock_telegram_notifier, mock_logger):
        self.mock_settings.telegram_bot_token = None
        pubsub_message = PubSubMessage(ack_id="1", data={}, publish_time=Mock())
        self.mock_parser.parse.side_effect = Exception("error")

        self.process_message_use_case._process_message(pubsub_message)

        mock_telegram_notifier.assert_not_called()
        mock_logger.warning.assert_called_with("Telegram fallback notifier not configured. Cannot send error alert.")

    def test_rule_name_filtering(self):
        pubsub_message = PubSubMessage(ack_id="1", data={}, publish_time=Mock())
        incident_data = IncidentData(
            raw_data={},
            project="p",
            project_id="pid",
            vteam=None,
            severity=LogLevel.ERROR,
            resource={},
            labels={},
            policy_name="GKE lost connection",
            state="open",
            summary="s",
            start_timestamp=None,
            end_timestamp=None,
            url=None,
            subject=None,
            documentation=None,
            observed_value=None,
        )

        self.mock_parser.parse.return_value = incident_data
        self.mock_incident_handler.can_handle.return_value = False

        self.process_message_use_case._process_message(pubsub_message)

        self.mock_parser.parse.assert_called_once_with(pubsub_message.data)
        self.mock_incident_handler.can_handle.assert_called_once_with(incident_data)
        self.mock_incident_handler.handle.assert_not_called()
        self.mock_notifier.send.assert_not_called()

    def test_find_handler_no_rule_name(self):
        mock_data = Mock()
        mock_data.rule_name = None

        handler = self.process_message_use_case._find_handler(mock_data)
        self.assertIsNone(handler)

    def test_find_handler_no_handler_for_type(self):
        mock_data = Mock()
        mock_data.rule_name = "some_rule"
        mock_data.type = "UNKNOWN_TYPE"

        handler = self.process_message_use_case._find_handler(mock_data)
        self.assertIsNone(handler)

    @patch("services.process.json")
    @patch("services.process.TelegramNotifier")
    def test_fallback_notification_json_serialization_error(self, mock_telegram_notifier, mock_json):
        mock_json.dumps.side_effect = TypeError("Unserializable")
        pubsub_message = PubSubMessage(ack_id="1", data={"data": "some data"}, publish_time=Mock())
        error = Exception("Processing failed")
        self.mock_parser.parse.side_effect = error

        mock_fallback_notifier_instance = Mock()
        mock_telegram_notifier.return_value = mock_fallback_notifier_instance

        self.process_message_use_case._process_message(pubsub_message)

        mock_json.dumps.assert_called_once_with(pubsub_message.data, indent=2, ensure_ascii=False)
        mock_fallback_notifier_instance.send.assert_called_once()
        fallback_notification = mock_fallback_notifier_instance.send.call_args[0][0]
        raw_message_part = next(p for p in fallback_notification.primary_parts if p[0] == "Raw Message")
        self.assertIn("Could not serialize raw message", raw_message_part[1])

    @patch("services.process.json")
    @patch("services.process.TelegramNotifier")
    def test_send_fallback_direct_json_error(self, mock_telegram_notifier, mock_json):
        mock_json.dumps.side_effect = TypeError("Unserializable")
        message = PubSubMessage(ack_id="1", data=object(), publish_time=Mock())
        error = Exception("Original error")

        mock_fallback_notifier_instance = Mock()
        mock_telegram_notifier.return_value = mock_fallback_notifier_instance

        self.process_message_use_case._send_fallback_notification(error, message)

        mock_fallback_notifier_instance.send.assert_called_once()
        fallback_notification = mock_fallback_notifier_instance.send.call_args[0][0]
        raw_message_part = next(p for p in fallback_notification.primary_parts if p[0] == "Raw Message")
        self.assertIn("Could not serialize raw message", raw_message_part[1])

    def test_run_and_stop_calls_message_source(self):
        self.process_message_use_case.run()
        self.mock_message_source.start.assert_called_once()

        self.process_message_use_case.stop()
        self.mock_message_source.stop.assert_called_once()