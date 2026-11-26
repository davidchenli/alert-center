from datetime import datetime

import pytest

from domain.enums import (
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
    return DefaultIncidentHandler()


@pytest.fixture
def base_incident_data():
    """提供標準測試用的 IncidentData 物件。"""
    return IncidentData(
        raw_data={},
        vteam="GT",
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


# --- Tests ---

@pytest.mark.parametrize(
    ("project_id", "raw_data", "expected"),
    [
        # 正常匹配（大小寫不敏感）
        ("xc-casino-dev", {"policy_user_labels": {"vteam": "gt"}}, True),
        ("xc-casino-dev", {"policy_user_labels": {"vteam": "GT"}}, True),
        # vteam 不符
        ("xc-casino-dev", {"policy_user_labels": {"vteam": "other"}}, False),
        # project_id 無對應的 VTeamProject
        ("unknown-project", {"policy_user_labels": {"vteam": "gt"}}, True),
        ("unknown-project", {"policy_user_labels": {}}, False),
        (None, {"policy_user_labels": {"vteam": "gt"}}, True),
        # 缺少 vteam 或 raw_data 結構異常
        ("xc-casino-dev", {"policy_user_labels": {}}, False),
        ("xc-casino-dev", {"policy_user_labels": {"vteam": ""}}, False),
        ("xc-casino-dev", {}, False),
        ("xc-casino-dev", None, False),
        ("xc-casino-dev", {"policy_user_labels": "invalid_type"}, False),
    ],
)
def test_can_handle(default_incident_handler, base_incident_data, project_id, raw_data, expected):
    base_incident_data.project_id = project_id
    base_incident_data.raw_data = raw_data
    assert default_incident_handler.can_handle(base_incident_data) is expected


@pytest.mark.parametrize(
    ("state", "expected_prefix"),
    [
        ("open", "[FIRING]"),
        ("OPEN", "[FIRING]"),
        ("CLOSED", "[RESOLVED]"),
        ("closed", "[RESOLVED]"),
        (None, "[FIRING]"),
    ],
)
def test_get_status_prefix(default_incident_handler, base_incident_data, state, expected_prefix):
    base_incident_data.state = state
    assert default_incident_handler._get_status_prefix(base_incident_data) == expected_prefix


@pytest.mark.parametrize(
    ("state", "severity", "expected_priority"),
    [
        ("open", LogLevel.EMERGENCY, NotificationPriority.P1),
        ("open", LogLevel.ALERT, NotificationPriority.P1),
        ("open", LogLevel.CRITICAL, NotificationPriority.P1),
        ("open", LogLevel.ERROR, NotificationPriority.P2),
        ("open", LogLevel.WARNING, NotificationPriority.P3),
        ("open", LogLevel.NOTICE, NotificationPriority.P4),
        ("open", LogLevel.INFO, NotificationPriority.P4),
        ("open", None, NotificationPriority.P3),  # 未知/無 severity 預設為 P3
        ("CLOSED", LogLevel.CRITICAL, NotificationPriority.P4),  # CLOSED 強制為 P4
        ("closed", LogLevel.EMERGENCY, NotificationPriority.P4),
    ],
)
def test_get_priority(default_incident_handler, base_incident_data, state, severity, expected_priority):
    base_incident_data.state = state
    base_incident_data.severity = severity
    assert default_incident_handler._get_priority(base_incident_data) == expected_priority


def test_get_targets_default(default_incident_handler, base_incident_data):
    base_incident_data.raw_data = {}
    assert default_incident_handler.get_targets(base_incident_data) == [NotificationTarget.GOOGLE_CHAT]

    base_incident_data.raw_data = {"policy_user_labels": {"target_1": "invalid_target"}}
    assert default_incident_handler.get_targets(base_incident_data) == [NotificationTarget.GOOGLE_CHAT]


def test_get_targets_from_user_labels(default_incident_handler, base_incident_data):
    base_incident_data.raw_data = {
        "policy_user_labels": {
            "target_1": "telegram",
            "target_2": "google_chat",
            "invalid_target": "unknown_platform",
            "other_label": "telegram",  # key 不包含 "target"，應被忽略
        }
    }
    targets = default_incident_handler.get_targets(base_incident_data)
    assert NotificationTarget.TELEGRAM in targets
    assert NotificationTarget.GOOGLE_CHAT in targets
    assert len(targets) == 2


@pytest.mark.parametrize(
    ("raw_data", "expected_webhook"),
    [
        ({}, None),
        ({"policy_user_labels": {}}, None),
        ({"policy_user_labels": {"webhook": "sre-test"}}, WebHook.SRE_TEST),
        ({"policy_user_labels": {"webhook": "invalid_webhook"}}, None),
    ],
)
def test_get_webhook_url(default_incident_handler, base_incident_data, raw_data, expected_webhook):
    base_incident_data.raw_data = raw_data
    assert default_incident_handler.get_webhook_url(base_incident_data) == expected_webhook


def test_get_tags(default_incident_handler, base_incident_data):
    base_incident_data.raw_data = {
        "policy_user_labels": {
            "group": "sre-sysb",
            "invalid_group": "non-existent-team",
            "other_key": "sre-sysb",  # key 不包含 "group"，應被忽略
        }
    }
    base_incident_data.project_id = "xc-casino-dev"

    tags = default_incident_handler.get_tags(base_incident_data)

    assert tags == [ResponderTag.SRE.value, VTeamTag.GT.value]


def test_get_tags_edge_cases(default_incident_handler, base_incident_data):
    # project_id 無對應 vteam，且無有效 group
    base_incident_data.project_id = "unknown-project"
    base_incident_data.raw_data = {"policy_user_labels": {}}
    assert default_incident_handler.get_tags(base_incident_data) == ['GT']

    # policy_user_labels 型別異常時應安全回傳空串列
    base_incident_data.raw_data = {"policy_user_labels": "not-a-dict"}
    assert default_incident_handler.get_tags(base_incident_data) == []


@pytest.mark.parametrize(
    ("state", "expected_title"),
    [
        ("open", "[FIRING] High CPU Usage"),
        ("CLOSED", "[RESOLVED] High CPU Usage"),
    ],
)
def test_get_title(default_incident_handler, base_incident_data, state, expected_title):
    """測試標題組合格式。"""
    base_incident_data.state = state
    base_incident_data.policy_name = "High CPU Usage"
    assert default_incident_handler.get_title(base_incident_data) == expected_title


def test_get_alias(default_incident_handler, base_incident_data):
    assert default_incident_handler.get_alias(base_incident_data) is None


def test_build_notifications(default_incident_handler, base_incident_data):
    base_incident_data.raw_data = {
        "policy_user_labels": {
            "group": "sre-sysb",
            "target_1": "telegram",
            "webhook": "sre-test",
        }
    }

    notifications = default_incident_handler.build_notifications(base_incident_data)

    assert len(notifications) == 1
    notification = notifications[0]

    assert isinstance(notification, Notification)
    assert notification.title == "[FIRING] High CPU Usage"
    assert notification.priority == NotificationPriority.P1
    assert notification.targets == [NotificationTarget.TELEGRAM]
    assert notification.tags == [ResponderTag.SRE.value, VTeamTag.GT.value]
    assert notification.alias is None
    assert notification.webhook == WebHook.SRE_TEST
    assert notification.metadata == base_incident_data.raw_data

    # 驗證 primary_parts 內容與值（且確認為 None 的 End Timestamp 已被過濾）
    primary_dict = dict(notification.primary_parts)
    assert primary_dict == {
        "State": "open",
        "Project": "xc-casino-dev",
        "Subject": "GCE Instance CPU Alert",
        "Value": "95.5%",
        "Start Timestamp": "2026-10-30T10:00:00",
        "Severity": LogLevel.CRITICAL.value,
    }
    assert "End Timestamp" not in primary_dict

    # 驗證 secondary_parts 內容與值
    secondary_dict = dict(notification.secondary_parts)
    assert secondary_dict == {
        "Documentation": "Please check the instance load.",
    }
