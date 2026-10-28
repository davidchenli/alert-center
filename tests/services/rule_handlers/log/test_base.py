import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock

from domain import KEY_URL
from domain import LogData, LogLevel, BaseData, ThresholdRule
from domain import NotificationStatus, NotificationTarget, SnoozeSource
from repositories.gateways.analytics_gateway import AnalyticsGateway
from services.rule_handlers.log.base import BaseLogHandler


class MockLogHandler(BaseLogHandler):
    """A concrete implementation of BaseLogHandler for testing purposes."""

    def __init__(self, bigquery_gateway: AnalyticsGateway, threshold_rules: dict[str, ThresholdRule]):
        super().__init__(bigquery_gateway, threshold_rules)
        self._can_handle = True

    def get_snooze_key(self, data: LogData) -> str | None:
        return "test_snooze_key"

    def get_snooze_duration(self, data: LogData) -> timedelta | None:
        return timedelta(minutes=5)

    def can_handle(self, data: BaseData) -> bool:
        return self._can_handle

    def get_targets(self, data: BaseData, extracted_data: dict) -> list[NotificationTarget]:
        return [NotificationTarget.TELEGRAM]


class TestBaseLogHandler(unittest.TestCase):

    def setUp(self):
        self.timestamp = datetime(2026, 1, 12, 11, 50, 8, 260478)
        self.mock_bigquery_gateway = Mock(spec=AnalyticsGateway)
        self.mock_threshold_rules = {
            "test_log": ThresholdRule(rule_name="test_log", threshold=10, period_seconds=60)
        }

        self.handler = MockLogHandler(
            bigquery_gateway=self.mock_bigquery_gateway,
            threshold_rules=self.mock_threshold_rules
        )
        self.sample_raw_data = {
            "severity": "ERROR",
            "resource": {
                "type": "test_resource",
                "labels": {"project_id": "test-project"}
            },
            "timestamp": self.timestamp.isoformat()
        }
        self.log_data = LogData(
            raw_data=self.sample_raw_data,
            log_name="test_log",
            severity=LogLevel.ERROR,
            project="test-project",
            project_id="test-project-id",
            message="A test message",
            resource=self.sample_raw_data["resource"],
            labels={"custom_label": "custom_value"},
            timestamp=self.timestamp,
            insert_id="insert_id",
        )

    def test_pre_check_skips_when_below_threshold(self):
        # Arrange: count is 8, threshold is 10. 8 + 1 < 10 is True, so pre_check should fail.
        self.mock_bigquery_gateway.count_recent_records.return_value = 8
        
        # Act
        result = self.handler.pre_check(self.log_data)

        # Assert
        self.assertFalse(result)
        self.mock_bigquery_gateway.count_recent_records.assert_called_once_with(
            "test_log", self.mock_threshold_rules["test_log"], self.log_data.raw_data
        )
        self.mock_bigquery_gateway.is_snoozed.assert_not_called()
        self.mock_bigquery_gateway.record.assert_called_once_with(
            self.log_data.insert_id, self.log_data.timestamp, self.log_data.rule_name, "test_snooze_key",
            NotificationStatus.SKIPPED_BELOW_THRESHOLD.value, self.log_data.raw_data
        )

    def test_pre_check_passes_when_at_threshold(self):
        # Arrange: count is 9, threshold is 10. 9 + 1 < 10 is False, so it proceeds.
        self.mock_bigquery_gateway.count_recent_records.return_value = 9
        self.mock_bigquery_gateway.is_snoozed.return_value = False

        # Act
        result = self.handler.pre_check(self.log_data)

        # Assert
        self.assertTrue(result)
        self.mock_bigquery_gateway.count_recent_records.assert_called_once()
        self.mock_bigquery_gateway.is_snoozed.assert_called_once()
        self.mock_bigquery_gateway.record.assert_not_called() # Record is not called if pre_check passes

    def test_pre_check_skips_when_snoozed(self):
        # Arrange: count is 10 (passes threshold), but it is snoozed.
        self.mock_bigquery_gateway.count_recent_records.return_value = 10
        self.mock_bigquery_gateway.is_snoozed.return_value = True
        
        # Act
        result = self.handler.pre_check(self.log_data)

        # Assert
        self.assertFalse(result)
        self.mock_bigquery_gateway.count_recent_records.assert_called_once()
        self.mock_bigquery_gateway.is_snoozed.assert_called_once()
        self.mock_bigquery_gateway.record.assert_called_once_with(
            self.log_data.insert_id, self.log_data.timestamp, self.log_data.rule_name, "test_snooze_key",
            NotificationStatus.SKIPPED_SNOOZED.value, self.log_data.raw_data
        )

    def test_build_notifications_snoozes_after_sending(self):
        # Arrange
        snooze_key = "test_snooze_key"
        snooze_duration = timedelta(minutes=5)
        self.handler.get_snooze_key = Mock(return_value=snooze_key)
        self.handler.get_snooze_duration = Mock(return_value=snooze_duration)

        # Act
        notifications = self.handler.build_notifications(self.log_data)

        # Assert
        self.assertEqual(len(notifications), 1)
        self.mock_bigquery_gateway.snooze.assert_called_once_with(
            snooze_key, current_time=self.log_data.timestamp, duration=snooze_duration, source=SnoozeSource.SYSTEM
        )
        self.mock_bigquery_gateway.record.assert_called_once_with(
            self.log_data.insert_id, self.log_data.timestamp, self.log_data.rule_name, snooze_key,
            NotificationStatus.PROCESSED.value, self.log_data.raw_data
        )

    def test_build_notifications_no_snooze_if_no_key(self):
        # Arrange
        self.handler.get_snooze_key = Mock(return_value=None)

        # Act
        self.handler.build_notifications(self.log_data)

        # Assert
        self.mock_bigquery_gateway.snooze.assert_not_called()
        self.mock_bigquery_gateway.record.assert_called_once_with(
            self.log_data.insert_id, self.log_data.timestamp, self.log_data.rule_name, None,
            NotificationStatus.PROCESSED.value, self.log_data.raw_data
        )

    def test_get_links_uses_raw_timestamp(self):
        # Arrange
        raw_timestamp = "2026-02-24T12:34:56.789Z"
        self.log_data.raw_data["timestamp"] = raw_timestamp
        # Change log_data.timestamp to a different value to ensure raw_timestamp is used
        self.log_data.timestamp = datetime(2026, 2, 24, 20, 34, 56) # TW time

        # Act
        links = self.handler._get_links(self.log_data)

        # Assert
        self.assertEqual(len(links), 1)
        label, url = links[0]
        self.assertEqual(label, KEY_URL)
        # Check for encoded timestamp and insertId
        from urllib.parse import quote
        expected_query_part = quote(f'insertId="{self.log_data.insert_id}" AND timestamp="{raw_timestamp}"')
        self.assertIn(f"query={expected_query_part}", url)
        self.assertIn(f"project={self.log_data.project_id}", url)
    def test_get_primary_parts_no_extract(self):
        parts = self.handler.get_primary_parts(self.log_data)
        
        parts_keys = {p[0] for p in parts if isinstance(p, tuple)}
        self.assertIn("Severity", parts_keys)
        self.assertIn("Timestamp", parts_keys)
        self.assertIn("Project", parts_keys)
        self.assertIn("Message", parts_keys)
        self.assertNotIn("Rule Name", parts_keys)

    def test_get_secondary_parts(self):
        parts = self.handler.get_secondary_parts(self.log_data)
        
        parts_keys = {p[0] for p in parts if isinstance(p, tuple)}
        self.assertIn("Rule Name", parts_keys)
        self.assertIn("Resource", parts_keys)
        self.assertIn("custom_label", parts_keys)
