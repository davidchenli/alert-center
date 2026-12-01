from datetime import datetime, timezone
from unittest.mock import PropertyMock, patch
from urllib.parse import quote

import pytest

from domain.enums import LogLevel, NotificationPriority, NotificationTarget, VTeamTag
from domain.models import LogData, Notification
from services.rule_handlers.log.default_handler import BaseLogHandler, get_value_from_path


class ConcreteLogHandler(BaseLogHandler):
    def can_handle(self, data: LogData) -> bool:
        return True

    def get_payload_extract_map(self, data: LogData) -> dict[str, str] | None:
        if data.raw_data and data.raw_data.get("_use_extract_map"):
            return {
                "Pod": "jsonPayload.pod_name",
                "Missing": "jsonPayload.non_existent.field",
            }
        return None


@pytest.fixture
def base_handler() -> BaseLogHandler:
    return BaseLogHandler()


@pytest.fixture
def concrete_handler() -> ConcreteLogHandler:
    return ConcreteLogHandler()


@pytest.fixture
def sample_log_data() -> LogData:
    return LogData(
        raw_data={
            "timestamp": "2026-12-01T05:00:00Z",
            "insertId": "insert-123",
            "jsonPayload": {"message": "json msg", "pod_name": "web-pod-1", "extra_key": "from_json"},
            "protoPayload": {"methodName": "SetIamPolicy"},
            "textPayload": "text msg",
            "resource": {"type": "k8s_container", "labels": {"cluster_name": "main-cluster"}},
        },
        project="my-project (PROD/GT)",
        project_id="my-project",
        vteam="GT",
        severity=LogLevel.ERROR,
        resource={"type": "k8s_container"},
        labels={"namespace": "default", "extra_key": "from_label"},
        message="default log message",
        timestamp=datetime(2026, 12, 1, 13, 0, 0, tzinfo=timezone.utc),
        log_name="projects/my-project/logs/stdout",
        insert_id="insert-123",
    )


def test_get_value_from_path():
    payload = {"a": {"b": {"c": "value"}}}
    assert get_value_from_path(payload, "a.b.c") == "value"
    assert get_value_from_path(payload, "a.b.missing") is None
    assert get_value_from_path(payload, "a.b.c.deeper") is None
    assert get_value_from_path(payload, "") is None
    assert get_value_from_path(None, "a.b") is None
    assert get_value_from_path("not-a-dict", "a") is None  # type: ignore[arg-type]


def test_payload_and_resource_helpers(base_handler, sample_log_data):
    assert base_handler._json_payload(sample_log_data)["pod_name"] == "web-pod-1"
    assert base_handler._proto_payload(sample_log_data)["methodName"] == "SetIamPolicy"
    assert base_handler._text_payload(sample_log_data) == "text msg"
    assert base_handler._resource_type(sample_log_data) == "k8s_container"
    assert base_handler._log_name(sample_log_data) == "projects/my-project/logs/stdout"

    sample_log_data.raw_data.pop("textPayload")
    assert base_handler._text_payload(sample_log_data) == "default log message"

    copied_labels = base_handler._labels(sample_log_data)
    copied_labels["mutated"] = "yes"
    assert "mutated" not in sample_log_data.labels


def test_severity_at_least(base_handler, sample_log_data):
    sample_log_data.severity = LogLevel.ERROR
    assert base_handler._severity_at_least(sample_log_data, "INFO") is True
    assert base_handler._severity_at_least(sample_log_data, "error") is True
    assert base_handler._severity_at_least(sample_log_data, "CRITICAL") is False
    assert base_handler._severity_at_least(sample_log_data, "INVALID") is False


def test_truncate_detail(base_handler):
    short_text = "x" * 100
    assert base_handler._truncate_detail(short_text) == short_text

    long_text = "x" * 2500
    truncated = base_handler._truncate_detail(long_text)
    assert truncated.startswith("x" * 2000)
    assert truncated.endswith("\n... (truncated, view full log in GCP)")


def test_get_label_priority_and_fallback(base_handler, sample_log_data):
    assert base_handler._get_label(sample_log_data, "extra_key") == "from_label"
    assert base_handler._get_label(sample_log_data, "pod_name") == "web-pod-1"
    assert base_handler._get_label(sample_log_data, "missing", default="n/a") == "n/a"


def test_base_defaults_and_title(base_handler, sample_log_data):
    assert base_handler.pre_check(sample_log_data) is True
    assert base_handler.can_handle(sample_log_data) is False
    assert base_handler.get_payload_extract_map(sample_log_data) is None
    assert base_handler.get_targets(sample_log_data) == [NotificationTarget.GOOGLE_CHAT]
    assert base_handler.get_alias(sample_log_data) is None
    assert base_handler.get_title(sample_log_data) == "Log Alert: [ERROR] projects/my-project/logs/stdout"

    sample_log_data.log_name = None
    assert base_handler.get_title(sample_log_data) == "Log Alert: [ERROR] k8s_container"

    sample_log_data.resource = {}
    sample_log_data.raw_data["resource"] = {}
    assert base_handler.get_title(sample_log_data) == "Log Alert: [ERROR] unknown-log"


def test_get_priority(base_handler, sample_log_data):
    sample_log_data.severity = LogLevel.CRITICAL
    assert base_handler.get_priority(sample_log_data) == NotificationPriority.P1

    sample_log_data.severity = LogLevel.ERROR
    assert base_handler.get_priority(sample_log_data) == NotificationPriority.P2

    sample_log_data.severity = LogLevel.WARNING
    assert base_handler.get_priority(sample_log_data) == NotificationPriority.P3

    sample_log_data.severity = LogLevel.INFO
    assert base_handler.get_priority(sample_log_data) == NotificationPriority.P4


def test_get_tags(base_handler, sample_log_data):
    assert base_handler.get_tags(sample_log_data) == [VTeamTag.GT.value]

    sample_log_data.vteam = "UNKNOWN_VTEAM"
    assert base_handler.get_tags(sample_log_data) == []


def test_primary_and_secondary_parts_without_extract_map(base_handler, sample_log_data):
    with patch.object(LogData, "rule_name", new_callable=PropertyMock, return_value="gke-error-rule"):
        primary = dict(base_handler.get_primary_parts(sample_log_data))
        assert primary["Severity"] == LogLevel.ERROR.value
        assert primary["Project"] == "my-project (PROD/GT)"
        assert primary["Message"] == "default log message"
        assert "Timestamp" in primary

        secondary = dict(base_handler.get_secondary_parts(sample_log_data))
        assert secondary["Rule Name"] == "gke-error-rule"
        assert secondary["Resource"] == "k8s_container"
        assert secondary["namespace"] == "default"
        assert "Original Message" not in secondary


def test_primary_and_secondary_parts_with_extract_map(concrete_handler, sample_log_data):
    sample_log_data.raw_data["_use_extract_map"] = True

    primary = dict(concrete_handler.get_primary_parts(sample_log_data))
    assert primary["Pod"] == "web-pod-1"
    assert "Missing" not in primary
    assert "Message" not in primary

    secondary = dict(concrete_handler.get_secondary_parts(sample_log_data))
    assert secondary["Original Message"] == "default log message"


def test_get_links(base_handler, sample_log_data):
    links = base_handler._get_links(sample_log_data)
    assert len(links) == 1
    label, url = links[0]
    assert label == "URL"
    expected_query = quote('insertId="insert-123" AND timestamp="2026-12-01T05:00:00Z"')
    assert url == f"https://console.cloud.google.com/logs/query;query={expected_query}?project=my-project"

    sample_log_data.insert_id = None
    assert base_handler._get_links(sample_log_data) == []


def test_build_notifications(base_handler, concrete_handler, sample_log_data):
    assert base_handler.build_notifications(sample_log_data) == []
    assert concrete_handler.build_notifications("not-log-data") == []  # type: ignore[arg-type]

    notifications = concrete_handler.build_notifications(sample_log_data)
    assert len(notifications) == 1
    notif = notifications[0]
    assert isinstance(notif, Notification)
    assert notif.priority == NotificationPriority.P2
    assert notif.targets == [NotificationTarget.GOOGLE_CHAT]
    assert notif.tags == [VTeamTag.GT.value]
    assert notif.metadata == sample_log_data.raw_data
    assert len(notif.links) == 1