import unittest
from datetime import datetime, timezone

from domain.enums import LogLevel
from domain.models import ApiData, CustomPayload, IncidentData, LogData
from services.message_parser import MessageParser


class TestMessageParser(unittest.TestCase):

    def setUp(self):
        self.parser = MessageParser(env="test")

    def test_parse_incident(self):
        incident_message = {
            "incident": {
                "policy_name": "Test Policy",
                "state": "open",
                "severity": "CRITICAL",
                "resource": {"labels": {"project_id": "test-project"}},
                "summary": "This is a test incident.",
                "started_at": 1678886400,
                "ended_at": 1678887000,
                "url": "http://incident.url",
                "documentation": {"content": "Test documentation"},
            }
        }
        result = self.parser.parse(incident_message)
        self.assertIsInstance(result, IncidentData)
        self.assertEqual(result.policy_name, "Test Policy")
        self.assertEqual(result.state, "open")
        self.assertEqual(result.severity, LogLevel.CRITICAL)
        self.assertEqual(result.project, "test-project (TEST/)")
        self.assertEqual(result.summary, "This is a test incident.")
        self.assertEqual(
            result.start_timestamp,
            self.parser.to_tw_time(datetime.fromtimestamp(1678886400, tz=timezone.utc)),
        )
        self.assertEqual(
            result.end_timestamp,
            self.parser.to_tw_time(datetime.fromtimestamp(1678887000, tz=timezone.utc)),
        )
        self.assertEqual(result.url, "http://incident.url")
        self.assertEqual(result.documentation, "Test documentation")

    def test_parse_incident_missing_optional_fields(self):
        incident_message = {
            "incident": {
                "policy_name": "Minimal Policy",
                "state": "closed",
                "severity": "INVALID_SEVERITY",
                "scoping_project_id": "test-project",
            }
        }
        result = self.parser.parse(incident_message)
        self.assertIsInstance(result, IncidentData)
        self.assertEqual(result.severity, LogLevel.INFO)  # Fallback
        self.assertIsNone(result.start_timestamp)
        self.assertIsNone(result.end_timestamp)
        self.assertIsNone(result.url)
        self.assertIsNone(result.documentation)

    def test_parse_log_with_json_payload(self):
        log_message = {
            "severity": "ERROR",
            "textPayload": "An error occurred",
            "project_id": "test-project",
            "timestamp": "2023-03-15T12:00:00Z",
        }
        result = self.parser.parse(log_message)
        self.assertIsInstance(result, LogData)
        self.assertEqual(result.severity, LogLevel.ERROR)
        self.assertEqual(result.project, "test-project (TEST/)")
        self.assertEqual("An error occurred", result.message)

    def test_parse_log_invalid_severity(self):
        log_message = {
            "severity": "GARBAGE",
            "payload": {"message": "log with weird severity"},
            "resource": {"type": "t", "labels": {"project_id": "p"}},
            "timestamp": "2023-03-15T12:00:00Z",
        }
        result = self.parser.parse(log_message)
        self.assertEqual(result.severity, LogLevel.INFO)

    def test_parse_log_no_payload(self):
        log_message = {
            "severity": "WARNING",
            "resource": {"type": "t", "labels": {"project_id": "p"}},
            "timestamp": "2023-03-15T12:00:00Z",
            "textPayload": "log without payload",
        }
        result = self.parser.parse(log_message)
        self.assertIsInstance(result, LogData)
        self.assertFalse(hasattr(result, "payload"))

    def test_parse_log_with_valid_custom_payload_in_json(self):
        custom_payload_dict = {
            "message": "This is a custom error message.",
        }
        log_message = {
            "severity": "ERROR",
            "service": "test-service",
            "payload": custom_payload_dict,
            "resource": {"type": "gce_instance", "labels": {"project_id": "test-project"}},
            "timestamp": "2023-03-15T12:00:00Z",
        }
        result = self.parser.parse(log_message)
        self.assertIsInstance(result, ApiData)
        self.assertEqual(result.service, "test-service")
        self.assertIsNotNone(result.payload)
        self.assertIsInstance(result.payload, CustomPayload)
        self.assertEqual(result.payload.message, "This is a custom error message.")

    def test_parse_log_with_custom_payload_missing_defaults(self):
        custom_payload_dict = {
            "message": "This is a custom error message.",
        }
        log_message = {
            "service": "service-a",
            "severity": "DEBUG",
            "payload": custom_payload_dict,
            "timestamp": "2023-03-15T12:00:00Z",
        }
        result = self.parser.parse(log_message)
        self.assertIsInstance(result, ApiData)
        self.assertEqual(result.project, " (TEST/)")
        self.assertIsNotNone(result.payload)
        self.assertEqual(result.payload.message, "This is a custom error message.")

    def test_parse_log_with_custom_payload_log_name_from_service(self):
        custom_payload_dict = {
            "message": "Custom log message.",
        }
        log_message = {
            "severity": "INFO",
            "level": "INFO",
            "service": "my-custom-service",
            "payload": custom_payload_dict,
            "resource": {"type": "gce_instance", "labels": {"project_id": "test-project"}},
            "timestamp": "2023-03-15T12:00:00Z",
        }
        result = self.parser.parse(log_message)
        self.assertIsInstance(result, ApiData)
        self.assertIsNotNone(result.payload)
        self.assertEqual(result.service, "my-custom-service")