from datetime import datetime
from unittest.mock import Mock

import pytest

from domain.enums import (
    Department,
    LogLevel,
    NotificationPriority,
    NotificationTarget,
    ResponderTag,
    VTeamTag,
    WebHook,
)
from domain.models import CustomPayload, LogData
from services.rule_handlers.log.handlers import CustomErrorLogHandler


@pytest.fixture
def custom_error_handler():
    return CustomErrorLogHandler()


@pytest.fixture
def sample_custom_payload():
    return CustomPayload(
        alias="ai-tag-error-alias",
        message="An unexpected error occurred.",
        log={
            "stage": "processing",
            "task": "data_upload",
            "error_detail": "Failed to connect to DB",
        },
        tags=["tag1", "tag2"],
        responders=[Department.SRE.value],
        notification_targets=[NotificationTarget.GOOGLE_CHAT],
    )


@pytest.fixture
def custom_log_data(sample_custom_payload):
    now = datetime.now()
    return LogData(
        raw_data={"jsonPayload": {"message": "raw log payload"}},
        vteam="GT",
        project="xc-casino-dev",
        project_id="xc-casino-dev",
        severity=LogLevel.ERROR,
        resource={"type": "k8s_container", "labels": {}},
        labels={"container_name": "ai-tag-worker"},
        service="ai-tag-system",
        payload=sample_custom_payload,
        timestamp=now.isoformat(),
        title=None,
        webhook=WebHook.SRE_TEST,
    )


def test_custom_error_can_handle_true(custom_error_handler, custom_log_data):
    assert custom_error_handler.can_handle(custom_log_data) is True


def test_custom_error_get_title_default(custom_error_handler, custom_log_data):
    title = custom_error_handler.get_title(custom_log_data)
    assert title == "[ERROR] Error in ai-tag-system"


def test_custom_error_get_title_with_custom_title(custom_error_handler, custom_log_data):
    custom_log_data.title = "Database Connection Timeout"
    title = custom_error_handler.get_title(custom_log_data)
    assert title == "[ERROR] Database Connection Timeout"


def test_custom_error_get_targets_from_payload(custom_error_handler, custom_log_data):
    targets = custom_error_handler.get_targets(custom_log_data)
    assert targets == [NotificationTarget.GOOGLE_CHAT]


def test_custom_error_get_targets_fallback_default(custom_error_handler, custom_log_data):
    custom_log_data.payload.notification_targets = None
    targets = custom_error_handler.get_targets(custom_log_data)
    assert targets == [NotificationTarget.GOOGLE_CHAT]


def test_custom_error_get_priority(custom_error_handler, custom_log_data):
    priority = custom_error_handler.get_priority(custom_log_data)
    assert priority == NotificationPriority.P2

    custom_log_data.severity = LogLevel.WARNING
    assert custom_error_handler.get_priority(custom_log_data) == NotificationPriority.P3

    custom_log_data.severity = LogLevel.INFO
    assert custom_error_handler.get_priority(custom_log_data) == NotificationPriority.P4


def test_custom_error_get_tags(custom_error_handler, custom_log_data):
    tags = custom_error_handler.get_tags(custom_log_data)

    assert "tag1" in tags
    assert "tag2" in tags
    assert ResponderTag.SRE.value in tags
    assert VTeamTag.GT.value in tags


def test_custom_error_get_primary_parts(custom_error_handler, custom_log_data):
    parts = custom_error_handler.get_primary_parts(custom_log_data)
    parts_dict = dict(parts)

    assert parts_dict["Project"] == "xc-casino-dev"
    assert parts_dict["Service"] == "ai-tag-system"
    assert parts_dict["Message"] == "An unexpected error occurred."
    assert parts_dict["Timestamp"] == custom_log_data.timestamp


def test_custom_error_get_secondary_parts(custom_error_handler, custom_log_data):
    """Test get_secondary_parts formats error_detail into code blocks and formats other keys."""
    parts = custom_error_handler.get_secondary_parts(custom_log_data)
    parts_dict = dict(parts)

    assert parts_dict["Detail"] == "<pre><code>Failed to connect to DB</code></pre>"
    assert parts_dict["Stage"] == "processing"
    assert parts_dict["Task"] == "data_upload"


def test_custom_error_get_secondary_parts_truncates_long_detail(custom_error_handler, custom_log_data):
    long_detail = "A" * 2500
    custom_log_data.payload.log["error_detail"] = long_detail

    parts = custom_error_handler.get_secondary_parts(custom_log_data)
    parts_dict = dict(parts)

    formatted_detail = parts_dict["Detail"]
    assert "... (truncated, view full log in GCP)" in formatted_detail
    assert len(formatted_detail) < 2500 + 100  # HTML tags + truncation msg


def test_custom_error_build_notifications_success(custom_error_handler, custom_log_data):
    custom_error_handler.can_handle = Mock(return_value=True)

    notifications = custom_error_handler.build_notifications(custom_log_data)

    assert len(notifications) == 1
    notification = notifications[0]

    assert notification.title == "[ERROR] Error in ai-tag-system"
    assert notification.priority == NotificationPriority.P2
    assert notification.targets == [NotificationTarget.GOOGLE_CHAT]
    assert notification.alias == "ai-tag-error-alias"
    assert notification.webhook == WebHook.SRE_TEST
    assert notification.metadata == {"jsonPayload": {"message": "raw log payload"}}
