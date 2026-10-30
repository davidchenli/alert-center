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
from domain.models import IncidentData, Notification
from services.rule_handlers.incident.handlers import DefaultIncidentHandler


# --- Fixtures ---

@pytest.fixture
def default_incident_handler():
    """建立 DefaultIncidentHandler 實例。"""

    # 由於 DefaultIncidentHandler 繼承 ABC 且沒有抽象方法，可以直接實例化測試
    class TestableDefaultIncidentHandler(DefaultIncidentHandler):
        def can_handle(self, data: IncidentData) -> bool:
            return True

    return TestableDefaultIncidentHandler()


@pytest.fixture
def base_incident_data():
    """提供標準測試用的 IncidentData 物件。"""
    return IncidentData(
        raw_data={},
        project="xc-casino-dev",
        project_id="xc-casino-dev",  # 屬於 VTeamProject.GT
        severity=LogLevel.CRITICAL,
        resource={"type": "gce_instance", "labels": {}},
        labels={},
        policy_name="High CPU Usage",
        state="open",
        summary="CPU usage exceeded 90%",
        start_timestamp=datetime(2026, 10, 30, 10, 0, 0),
        end_timestamp=None,
        url="https://console.cloud.google.com/monitoring",
        subject="GCE Instance CPU Alert",
        documentation="Please check the instance load.",
        observed_value="95.5%",
    )


def test_get_status_prefix(default_incident_handler, base_incident_data):
    base_incident_data.state = "open"
    assert default_incident_handler._get_status_prefix(base_incident_data) == "[FIRING]"

    base_incident_data.state = "CLOSED"
    assert default_incident_handler._get_status_prefix(base_incident_data) == "[RESOLVED]"

    base_incident_data.state = "closed"
    assert default_incident_handler._get_status_prefix(base_incident_data) == "[RESOLVED]"


def test_get_priority(default_incident_handler, base_incident_data):
    base_incident_data.state = "open"
    base_incident_data.severity = LogLevel.CRITICAL
    assert default_incident_handler._get_priority(base_incident_data) == NotificationPriority.P1

    base_incident_data.severity = LogLevel.ERROR
    assert default_incident_handler._get_priority(base_incident_data) == NotificationPriority.P2

    base_incident_data.severity = LogLevel.WARNING
    assert default_incident_handler._get_priority(base_incident_data) == NotificationPriority.P3

    base_incident_data.state = "CLOSED"
    base_incident_data.severity = LogLevel.CRITICAL
    assert default_incident_handler._get_priority(base_incident_data) == NotificationPriority.P4


def test_get_targets_default(default_incident_handler, base_incident_data):
    base_incident_data.raw_data = {}
    targets = default_incident_handler.get_targets(base_incident_data)
    assert targets == [NotificationTarget.GOOGLE_CHAT]


def test_get_targets_from_user_labels(default_incident_handler, base_incident_data):
    base_incident_data.raw_data = {
        "policy_user_labels": {
            "target_1": "telegram",
            "target_2": "google_chat",
            "invalid_target": "unknown_platform",
        }
    }
    targets = default_incident_handler.get_targets(base_incident_data)
    assert NotificationTarget.TELEGRAM in targets
    assert NotificationTarget.GOOGLE_CHAT in targets
    assert len(targets) == 2


def test_get_webhook_url(default_incident_handler, base_incident_data):
    base_incident_data.raw_data = {}
    assert default_incident_handler.get_webhook_url(base_incident_data) is None

    base_incident_data.raw_data = {"policy_user_labels": {"webhook": "sre"}}
    assert default_incident_handler.get_webhook_url(base_incident_data) == WebHook.SRE

    base_incident_data.raw_data = {"policy_user_labels": {"webhook": "invalid_webhook"}}
    assert default_incident_handler.get_webhook_url(base_incident_data) is None


def test_get_tags(default_incident_handler, base_incident_data):
    base_incident_data.raw_data = {
        "policy_user_labels": {
            "team_1": "sre-sysb"
        }
    }
    base_incident_data.project_id = "xc-casino-dev"

    tags = default_incident_handler.get_tags(base_incident_data)

    assert ResponderTag.SRE.value in tags
    assert VTeamTag.GT.value in tags


def test_get_title(default_incident_handler, base_incident_data):
    """測試標題組合格式。"""
    base_incident_data.state = "open"
    base_incident_data.policy_name = "High CPU Usage"
    assert default_incident_handler.get_title(base_incident_data) == "[FIRING] High CPU Usage"

    base_incident_data.state = "CLOSED"
    assert default_incident_handler.get_title(base_incident_data) == "[RESOLVED] High CPU Usage"


def test_build_notifications(default_incident_handler, base_incident_data):
    notifications = default_incident_handler.build_notifications(base_incident_data)

    assert len(notifications) == 1
    notification = notifications[0]

    assert isinstance(notification, Notification)
    assert notification.title == "[FIRING] High CPU Usage"
    assert notification.priority == NotificationPriority.P1

    primary_keys = [item[0] for item in notification.primary_parts if isinstance(item, tuple)]
    assert "State" in primary_keys
    assert "Project" in primary_keys
    assert "Subject" in primary_keys
    assert "Value" in primary_keys
    assert "Start Timestamp" in primary_keys
    assert "Severity" in primary_keys

    secondary_keys = [item[0] for item in notification.secondary_parts if isinstance(item, tuple)]
    assert "Documentation" in secondary_keys
