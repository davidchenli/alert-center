import unittest
from datetime import datetime

from domain import LogLevel
from domain import CustomPayload, IncidentData, LogData
from services.message_parser import MessageParser


class TestMessageParser(unittest.TestCase):

    def setUp(self):
        self.parser = MessageParser(env="test", platform="test-platform")

    def test_parse_incident(self):
        incident_message = {
            "incident": {
                "policy_name": "Test Policy",
                "state": "open",
                "severity": "CRITICAL",
                "scoping_project_id": "test-project",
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
        self.assertEqual(result.project, "test-project (TEST-TEST-PLATFORM)")
        self.assertEqual(result.summary, "This is a test incident.")
        self.assertEqual(result.start_timestamp, self.parser.to_tw_time(datetime.fromtimestamp(1678886400)))
        self.assertEqual(result.end_timestamp, self.parser.to_tw_time(datetime.fromtimestamp(1678887000)))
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
            "jsonPayload": {"message": "An error occurred", "code": 500},
            "resource": {"type": "gce_instance", "labels": {"project_id": "test-project"}},
            "timestamp": "2023-03-15T12:00:00Z",
            "labels": {"source": "test"},
        }
        result = self.parser.parse(log_message)
        self.assertIsInstance(result, LogData)
        self.assertEqual(result.log_name, "gce_instance")
        self.assertEqual(result.severity, LogLevel.ERROR)
        self.assertEqual(result.project, "test-project (TEST-TEST-PLATFORM)")
        self.assertIn('"message": "An error occurred"', result.message)
        self.assertEqual(result.timestamp, datetime.fromisoformat("2023-03-15T12:00:00Z"))
        self.assertEqual(result.labels, {"project_id": "test-project"})
        self.assertIsNone(result.custom_payload)

    def test_parse_log_with_text_payload(self):
        log_message = {
            "severity": "INFO",
            "textPayload": "This is a text log.",
            "resource": {"type": "test_resource", "labels": {"project_id": "test-project"}},
            "timestamp": "2023-03-15T12:00:00Z",
        }
        result = self.parser.parse(log_message)
        self.assertIsInstance(result, LogData)
        self.assertEqual(result.log_name, "test_resource")
        self.assertEqual(result.message, "This is a text log.")
        self.assertIsNone(result.custom_payload)

    def test_parse_log_invalid_severity(self):
        log_message = {
            "severity": "GARBAGE",
            "textPayload": "log with weird severity",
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
        }
        result = self.parser.parse(log_message)
        self.assertEqual(result.message, "")

    def test_parse_log_with_valid_custom_payload_in_json(self):
        custom_payload_dict = {
            "env": "prod",
            "service": "test-service",
            "log_type": "test-log",
            "level": "FATAL",
            "message": "This is a custom error message.",
            "timestamp": "2023-03-16T12:00:00Z",
        }
        log_message = {
            "severity": "ERROR",
            "jsonPayload": custom_payload_dict,
            "resource": {"type": "gce_instance", "labels": {"project_id": "test-project"}},
            "timestamp": "2023-03-15T12:00:00Z",
        }
        result = self.parser.parse(log_message)
        self.assertIsInstance(result, LogData)
        self.assertIsNotNone(result.custom_payload)
        self.assertIsInstance(result.custom_payload, CustomPayload)
        self.assertEqual(result.custom_payload.service, "test-service")
        self.assertEqual(result.custom_payload.env, "prod")
        self.assertEqual(result.message, "This is a custom error message.")

    def test_parse_log_with_custom_payload_missing_defaults(self):
        custom_payload_dict = {
            "service": "service-a",
            "log_type": "type-b",
            "timestamp": "2023-03-16T12:00:00Z",
        }
        log_message = {
            "severity": "DEBUG",
            "jsonPayload": custom_payload_dict,
            "resource": {"type": "gce_instance", "labels": {"project_id": "test-project"}},
            "timestamp": "2023-03-15T12:00:00Z",
        }
        result = self.parser.parse(log_message)
        self.assertIsInstance(result, LogData)
        self.assertIsNotNone(result.custom_payload)
        # Check that defaults are filled
        self.assertEqual(result.custom_payload.env, "test")  # from parser
        self.assertEqual(result.custom_payload.level, "DEBUG")  # from severity
        generated_message = "Log from service 'service-a' of type 'type-b'"
        self.assertEqual(result.custom_payload.message, generated_message)
        # Check that the main message is overridden by the generated one
        self.assertEqual(result.message, generated_message)

    def test_parse_log_with_invalid_custom_payload(self):
        # Missing 'service', which is required
        invalid_payload = {
            "log_type": "test-log",
            "message": "This should not be parsed as custom.",
            "timestamp": "2023-03-16T12:00:00Z",
        }
        log_message = {
            "severity": "INFO",
            "jsonPayload": invalid_payload,
            "resource": {"type": "gce_instance", "labels": {"project_id": "test-project"}},
            "timestamp": "2023-03-15T12:00:00Z",
        }
        result = self.parser.parse(log_message)
        self.assertIsInstance(result, LogData)
        self.assertIsNone(result.custom_payload)
        # Check that the message is the original JSON dump, not the custom one
        self.assertIn('"message": "This should not be parsed as custom."', result.message)
        self.assertTrue(result.message.startswith("<pre><code>"))

    def test_parse_log_with_custom_payload_log_name_from_service(self):
        custom_payload_dict = {
            "env": "prod",
            "service": "my-custom-service",
            "log_type": "some-type",
            "level": "INFO",
            "message": "Custom log message.",
            "timestamp": "2023-03-16T13:00:00Z",
        }
        log_message = {
            "severity": "INFO",
            "jsonPayload": custom_payload_dict,
            "resource": {"type": "gce_instance", "labels": {"project_id": "test-project"}},
            "timestamp": "2023-03-15T12:00:00Z",
        }
        result = self.parser.parse(log_message)
        self.assertIsInstance(result, LogData)
        self.assertIsNotNone(result.custom_payload)
        self.assertEqual(result.log_name, "my-custom-service")


