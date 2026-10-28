import unittest
from unittest.mock import Mock, patch

from domain import Environment
from domain import IncidentData, LogData, Notification, PubSubMessage, ThresholdRule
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
        self.mock_notifier = Mock()
        self.mock_bigquery_gateway = Mock()

        # Setup threshold rule for BigQuery gateway
        self.threshold_rule = ThresholdRule(
            rule_name="test_log_rule",
            threshold=5,
            period_seconds=3600,
            group_by_fields=[]
        )
        self.mock_bigquery_gateway.get_active_threshold_rules.return_value = [self.threshold_rule]
        self.mock_bigquery_gateway.record.return_value = None

        self.process_message_use_case = ProcessMessage(
            message_source=self.mock_message_source,
            parser=self.mock_parser,
            settings=self.mock_settings,
            incident_handlers=[self.mock_incident_handler],
            log_handlers=[self.mock_log_handler],
            notifier=self.mock_notifier,
        )

        # _threshold_rules is now handled by LogRegistry, so no need to set here.


    def test_process_incident_message_successfully(self):
        pubsub_message = PubSubMessage(ack_id="1", data={"incident": {}}, publish_time=Mock())
        incident_data = IncidentData(raw_data={}, policy_name="test_policy", state="open", severity="ERROR",
                                     project="p", project_id="pid", summary="s", resource={}, labels={},
                                     start_timestamp=None,
                                     end_timestamp=None, url=None, documentation=None, observed_value=None)
        notification = Notification(title="Test Notification", targets=[])

        self.mock_parser.parse.return_value = incident_data
        self.mock_incident_handler.can_handle.return_value = True
        self.mock_incident_handler.handle.return_value = [notification]
        self.mock_notifier.send.return_value = True

        # We test the private method `_process_message` directly as `run` is a blocking call.
        self.process_message_use_case._process_message(pubsub_message)

        self.mock_parser.parse.assert_called_once_with(pubsub_message.data)
        self.mock_incident_handler.can_handle.assert_called_once_with(incident_data)
        self.mock_incident_handler.handle.assert_called_once_with(incident_data)

        # Check that tags were added
        self.assertIn("platform:test-platform", notification.tags)
        self.assertIn("env:TEST", notification.tags)
        self.assertIn("service:test-service", notification.tags)

        self.mock_notifier.send.assert_called_once_with(notification)

    def test_process_log_message_successfully(self):
        pubsub_message = PubSubMessage(ack_id="1", data={"log": {}}, publish_time=Mock())
        log_data = LogData(raw_data={}, log_name="test_log_rule", severity="INFO",
                           project="p", project_id="pid", message="m",
                           resource={}, labels={}, timestamp=Mock(), insert_id="insert-id")
        notification = Notification(title="Test Log Notification", targets=[])

        self.mock_parser.parse.return_value = log_data
        self.mock_log_handler.can_handle.return_value = True
        self.mock_log_handler.handle.return_value = [notification]
        self.mock_log_handler.get_snooze_key.return_value = "some-snooze-key"
        self.mock_notifier.send.return_value = True
        # Threshold rules are now inside LogHandler, this mock is likely no longer directly called here.
        # This test now focuses on `ProcessMessage` orchestrating the call to `handler.handle`.
        # The threshold logic is tested in `test_base_log_handler.py`

        self.process_message_use_case._process_message(pubsub_message)

        self.mock_parser.parse.assert_called_once_with(pubsub_message.data)
        # self.mock_bigquery_gateway.record.assert_called_once_with(log_data, "some-snooze-key") # Removed as logic moved
        # self.mock_bigquery_gateway.count_recent_records.assert_called_once_with(log_data, self.threshold_rule) # Removed as logic moved
        self.mock_log_handler.can_handle.assert_called_once_with(log_data) # This is called inside _find_handler
        self.mock_log_handler.handle.assert_called_once_with(log_data)
        self.mock_notifier.send.assert_called_once_with(notification)

    def test_no_handler_found(self):
        pubsub_message = PubSubMessage(ack_id="1", data={"incident": {}}, publish_time=Mock())
        incident_data = IncidentData(raw_data={}, policy_name="unhandled_policy", state="open", severity="ERROR",
                                     project="p", project_id="pid", summary="s", resource={}, labels={},
                                     start_timestamp=None, end_timestamp=None, url=None, documentation=None,
                                     observed_value=None)

        self.mock_parser.parse.return_value = incident_data
        self.mock_incident_handler.can_handle.return_value = False  # No handler can handle this

        self.process_message_use_case._process_message(pubsub_message)

        self.mock_parser.parse.assert_called_once_with(pubsub_message.data)
        self.mock_incident_handler.can_handle.assert_called_once_with(incident_data)
        self.mock_incident_handler.handle.assert_not_called()
        self.mock_notifier.send.assert_not_called()

    @patch('src.audit_monitor_alert.services.process.TelegramNotifier')
    def test_processing_error_sends_fallback_notification(self, mock_telegram_notifier):
        pubsub_message = PubSubMessage(ack_id="1", data={"incident": {}}, publish_time=Mock())
        error = Exception("Parsing failed")
        self.mock_parser.parse.side_effect = error

        mock_fallback_notifier_instance = Mock()
        mock_telegram_notifier.return_value = mock_fallback_notifier_instance

        with self.assertRaises(Exception):
            self.process_message_use_case._process_message(pubsub_message)

        mock_telegram_notifier.assert_called_once_with(
            bot_token=self.mock_settings.telegram_bot_token,
            chat_id=self.mock_settings.telegram_chat_id
        )
        mock_fallback_notifier_instance.send.assert_called_once()
        fallback_notification = mock_fallback_notifier_instance.send.call_args[0][0]
        self.assertEqual(fallback_notification.title, "Audit Monitor Alert - Unhandled Processing Error") # Removed emoji
        self.assertIn(("Error Message", "Parsing failed"), fallback_notification.primary_parts)

    @patch('src.audit_monitor_alert.services.process.logger')
    @patch('src.audit_monitor_alert.services.process.TelegramNotifier')
    def test_fallback_notification_not_sent_if_no_config(self, mock_telegram_notifier, mock_logger):
        # Arrange: No Telegram token is configured
        self.mock_settings.telegram_bot_token = None
        pubsub_message = PubSubMessage(ack_id="1", data={}, publish_time=Mock())
        self.mock_parser.parse.side_effect = Exception("error")

        # Act & Assert: The original exception should still be raised
        with self.assertRaises(Exception):
            self.process_message_use_case._process_message(pubsub_message)

        # Assert: Check that the adapter was not called and a warning was logged
        mock_telegram_notifier.assert_not_called()
        mock_logger.warning.assert_called_with("Telegram fallback notifier not configured. Cannot send error alert.")

    def test_rule_name_filtering(self):
        pubsub_message = PubSubMessage(ack_id="1", data={}, publish_time=Mock())
        incident_data = IncidentData(raw_data={}, policy_name="GKE lost connection", state="open", severity="ERROR",
                                     project="p", project_id="pid", summary="s", resource={}, labels={},
                                     start_timestamp=None, end_timestamp=None, url=None, documentation=None,
                                     observed_value=None)

        self.mock_parser.parse.return_value = incident_data

        self.mock_incident_handler.can_handle.return_value = False  # No handler can handle this, so it should be filtered out
        self.process_message_use_case._process_message(pubsub_message)

        self.mock_parser.parse.assert_called_once_with(pubsub_message.data)
        self.mock_incident_handler.can_handle.assert_called_once_with(incident_data)
        self.mock_incident_handler.handle.assert_not_called()
        self.mock_notifier.send.assert_not_called()

    def test_find_handler_no_rule_name(self):
        # Set rule_name to None
        self.mock_parser.parse.return_value.rule_name = None

        # We test the private method `_find_handler`
        handler = self.process_message_use_case._find_handler(self.mock_parser.parse.return_value)

        self.assertIsNone(handler)

    def test_find_handler_no_handler_for_type(self):
        # A data type that has no configured handlers
        self.mock_parser.parse.return_value.type = "UNKNOWN_TYPE"

        handler = self.process_message_use_case._find_handler(self.mock_parser.parse.return_value)

        self.assertIsNone(handler)

    @patch('src.audit_monitor_alert.services.process.json')
    @patch('src.audit_monitor_alert.services.process.TelegramNotifier')
    def test_fallback_notification_json_serialization_error(self, mock_telegram_notifier, mock_json):
        # Arrange: Make json.dumps raise an exception
        mock_json.dumps.side_effect = TypeError("Unserializable")
        pubsub_message = PubSubMessage(ack_id="1", data={"data": "some data"}, publish_time=Mock())
        error = Exception("Processing failed")
        self.mock_parser.parse.side_effect = error

        mock_fallback_notifier_instance = Mock()
        mock_telegram_notifier.return_value = mock_fallback_notifier_instance

        # Act & Assert
        with self.assertRaises(Exception):
            self.process_message_use_case._process_message(pubsub_message)

        # Ensure the part that tried to dump the json was called
        mock_json.dumps.assert_called_once_with(pubsub_message.data, indent=2, ensure_ascii=False)

        # Check that the fallback notification was sent with the correct message
        mock_fallback_notifier_instance.send.assert_called_once()
        fallback_notification = mock_fallback_notifier_instance.send.call_args[0][0]
        raw_message_part = next(p for p in fallback_notification.primary_parts if p[0] == "Raw Message")
        self.assertIn("Could not serialize raw message", raw_message_part[1])

    @patch('src.audit_monitor_alert.services.process.json')
    @patch('src.audit_monitor_alert.services.process.TelegramNotifier')
    def test_send_fallback_direct_json_error(self, mock_telegram_notifier, mock_json):
        # Arrange
        mock_json.dumps.side_effect = TypeError("Unserializable")
        message = PubSubMessage(ack_id="1", data=object(), publish_time=Mock())
        error = Exception("Original error")

        mock_fallback_notifier_instance = Mock()
        mock_telegram_notifier.return_value = mock_fallback_notifier_instance

        # Act
        self.process_message_use_case._send_fallback_notification(error, message)

        # Assert
        mock_fallback_notifier_instance.send.assert_called_once()
        fallback_notification = mock_fallback_notifier_instance.send.call_args[0][0]
        raw_message_part = next(p for p in fallback_notification.primary_parts if p[0] == "Raw Message")
        self.assertIn("Could not serialize raw message", raw_message_part[1])

    def test_run_and_stop_calls_message_source(self):
        self.process_message_use_case.run()
        self.mock_message_source.start.assert_called_once()

        self.process_message_use_case.stop()
        self.mock_message_source.stop.assert_called_once()


