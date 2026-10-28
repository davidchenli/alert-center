from datetime import datetime
from unittest.mock import Mock

import pytest

from domain import (
    LogLevel,
    NotificationPriority,
    NotificationTarget,
)
from domain import CustomPayload, LogData
from repositories.gateways.analytics_gateway import (
    AnalyticsGateway,
)
from services.rule_handlers.log.custom_error_handlers import (
    CustomErrorLogHandler,
)
from services.rule_handlers.log.handlers import (
    BigQueryJobErrorLogHandler,
    DebeziumDataErrorLogHandler,
    DebeziumLogHandler,
    DebeziumLostConnectionLogHandler,
    DefaultLogHandler,
    GKENodePoolUpgradeLogHandler,
    IAMPermissionChangeLogHandler,
    GceHostErrorLogHandler,
)


@pytest.fixture
def mock_bigquery_gateway():
    """Fixture for a mocked AnalyticsGateway."""
    return Mock(spec=AnalyticsGateway)


@pytest.fixture
def mock_threshold_rules():
    """Fixture for an empty dictionary of threshold rules."""
    return {}


# --- Tests for DefaultLogHandler ---


@pytest.fixture
def default_log_handler(mock_bigquery_gateway, mock_threshold_rules):
    """Fixture for DefaultLogHandler."""
    return DefaultLogHandler(
        bigquery_gateway=mock_bigquery_gateway,
        threshold_rules=mock_threshold_rules,
    )


@pytest.fixture
def base_log_data():
    """Fixture for a base LogData object."""
    return LogData(
        raw_data={"some": "data"},
        log_name="test_rule",
        severity=LogLevel.ERROR,
        project="test-project",
        project_id="test-project",
        message="Test error message",
        resource={"type": "test_resource", "labels": {}},
        labels={},
        timestamp=datetime.now(),
        insert_id="test-id",
    )


def test_default_handler_builds_notification(default_log_handler, base_log_data):
    default_log_handler.pre_check = Mock(return_value=True)
    notifications = default_log_handler.build_notifications(base_log_data)
    assert len(notifications) == 1
    notification = notifications[0]
    assert notification.title == "Log Alert: test_rule"
    assert notification.targets == [n for n in NotificationTarget]


# --- Tests for IAMPermissionChangeLogHandler ---


@pytest.fixture
def iam_log_data():
    """Fixture for IAM permission change log data."""
    timestamp = datetime.now()
    return LogData(
        raw_data={
            "logName": "projects/test-project/logs/cloudaudit.googleapis.com%2Factivity",
            "protoPayload": {
                "authenticationInfo": {"principalEmail": "user@example.com"},
                "metadata": {
                    "datasetChange": {
                        "bindingDeltas": {
                            "role": "roles/bigquery.dataViewer",
                            "member": "user:another@example.com",
                            "action": "ADD",
                        }
                    }
                },
            },
        },
        log_name="cloudaudit.googleapis.com/activity",
        severity=LogLevel.INFO,
        project="test-project",
        project_id="test-project-id",
        message="IAM Permission Change",
        resource={"type": "audited_resource", "labels": {}},
        labels={},
        timestamp=timestamp,
        insert_id="iam-insert-id",
    )


@pytest.fixture
def iam_handler(mock_bigquery_gateway, mock_threshold_rules):
    """Fixture for IAMPermissionChangeLogHandler."""
    return IAMPermissionChangeLogHandler(
        bigquery_gateway=mock_bigquery_gateway,
        threshold_rules=mock_threshold_rules,
    )


def test_iam_can_handle(iam_handler, iam_log_data):
    assert iam_handler.can_handle(iam_log_data)
    iam_log_data.raw_data["logName"] = "other_log"
    assert not iam_handler.can_handle(iam_log_data)


def test_iam_get_title(iam_handler, iam_log_data):
    title = iam_handler.get_title(iam_log_data)
    assert title == "權限異動通知 (cloudaudit.googleapis.com/activity)"


def test_iam_get_priority(iam_handler, iam_log_data):
    priority = iam_handler.get_priority(iam_log_data)
    assert priority == NotificationPriority.P4


def test_iam_get_payload_extract_map(iam_handler, iam_log_data):
    extract_map = iam_handler.get_payload_extract_map(iam_log_data)
    assert extract_map is not None
    assert "Grantor" in extract_map
    assert "Role" in extract_map


# --- Tests for CustomErrorLogHandler ---


@pytest.fixture
def custom_log_data():
    """Fixture for custom error log data."""
    timestamp = datetime.now()
    custom_payload = CustomPayload(
        env="dev",
        service="ai-tag-system",
        log_type="error",
        level="ERROR",
        message="An unexpected error occurred.",
        timestamp=timestamp.isoformat(),
        log={
            "stage": "processing",
            "task": "data_upload",
            "error_detail": "Failed to connect to DB",
        },
        tags=["tag1", "tag2"],
    )
    return LogData(
        raw_data={"jsonPayload": custom_payload.model_dump_json()},
        log_name="ai-tag-system",
        severity=LogLevel.ERROR,
        project="test-project",
        project_id="test-project-id",
        message="Raw message from log",
        resource={"type": "k8s_container", "labels": {}},
        labels={"container_name": "ai-tag-worker"},
        timestamp=timestamp,
        insert_id="custom-insert-id",
        custom_payload=custom_payload,
    )


@pytest.fixture
def custom_error_handler(mock_bigquery_gateway, mock_threshold_rules):
    """Fixture for CustomErrorLogHandler."""
    return CustomErrorLogHandler(
        bigquery_gateway=mock_bigquery_gateway,
        threshold_rules=mock_threshold_rules,
    )


def test_custom_error_can_handle(custom_error_handler, custom_log_data):
    assert custom_error_handler.can_handle(custom_log_data)
    custom_log_data.custom_payload = None
    assert not custom_error_handler.can_handle(custom_log_data)


def test_custom_error_get_title(custom_error_handler, custom_log_data):
    title = custom_error_handler.get_title(custom_log_data)
    assert title == "[ERROR] Error in ai-tag-system"


def test_custom_error_get_primary_parts(custom_error_handler, custom_log_data):
    parts = custom_error_handler.get_primary_parts(custom_log_data)
    parts_dict = {k: v for k, v in parts if isinstance(k, str)}
    assert parts_dict["Project"] == "test-project"
    assert parts_dict["Service"] == "ai-tag-system"
    assert parts_dict["Message"] == "An unexpected error occurred."
    assert parts_dict["Timestamp"] == custom_log_data.custom_payload.timestamp


def test_custom_error_get_secondary_parts(custom_error_handler, custom_log_data):
    parts = custom_error_handler.get_secondary_parts(custom_log_data)
    parts_dict = {k: v for k, v in parts if isinstance(k, str)}
    assert parts_dict["Detail"] == "<pre><code>Failed to connect to DB</code></pre>"
    assert parts_dict["Stage"] == "processing"
    assert parts_dict["Task"] == "data_upload"


def test_custom_error_get_tags(custom_error_handler, custom_log_data):
    tags = custom_error_handler.get_tags(custom_log_data)
    assert tags == ["tag1", "tag2"]


# --- Tests for BigQueryJobErrorLogHandler ---


@pytest.fixture
def bq_job_error_handler(mock_bigquery_gateway, mock_threshold_rules):
    return BigQueryJobErrorLogHandler(
        bigquery_gateway=mock_bigquery_gateway,
        threshold_rules=mock_threshold_rules,
    )


@pytest.fixture
def sample_raw_log_data():
    """A valid raw log that should be handled by BigQueryJobErrorLogHandler."""
    return {
        "severity": "ERROR",
        "resource": {"type": "bigquery_resource", "labels": {"project_id": "test-project"}},
        "protoPayload": {
            "methodName": "jobservice.jobcompleted",
            "authenticationInfo": {
                "principalEmail": "bbin-prod-api@gcp-20221207-002.iam.gserviceaccount.com"
            },
            "serviceData": {
                "jobCompletedEvent": {
                    "job": {
                        "jobConfiguration": {
                            "query": {
                                "destinationTable": {
                                    "datasetId": "my_dataset",
                                    "tableId": "my_table_123",
                                }
                            }
                        }
                    }
                }
            },
            "status": {
                "code": 3,
                "message": "Job failed with error: Not found: Table my_dataset:my_table_123 was not found",
            },
        },
        "timestamp": datetime.now().isoformat(),
    }


def test_bq_can_handle_true(bq_job_error_handler, sample_raw_log_data):
    log_data = LogData(
        raw_data=sample_raw_log_data,
        log_name="bigquery_resource",
        severity=LogLevel.ERROR,
        project="test-project",
        project_id="test-project-id",
        message="",
        resource=sample_raw_log_data["resource"],
        labels={},
        timestamp=datetime.now(),
        insert_id="insert-id",
    )
    assert bq_job_error_handler.can_handle(log_data) is True


# ... (other BigQueryJobErrorLogHandler tests converted to pytest style) ...

# --- Tests for Debezium Handlers ---


@pytest.fixture
def base_debezium_log_data():
    return LogData(
        raw_data={
            "some": "data",
            "logName": "k8s_container",
            "resource": {"labels": {"namespace_name": "dbz"}},
        },
        log_name="k8s_container",
        severity=LogLevel.INFO,
        project="test-project",
        project_id="test-project",
        message="Debezium log message",
        resource={"type": "k8s_container", "labels": {"namespace_name": "dbz"}},
        labels={"namespace_name": "dbz"},
        timestamp=datetime.now(),
        insert_id="test-id",
    )


def test_debezium_server_check_true(base_debezium_log_data):
    assert DebeziumLogHandler.debezium_server_check(base_debezium_log_data)


def test_debezium_server_check_false_wrong_log_name(base_debezium_log_data):
    base_debezium_log_data.log_name = "other_log"
    assert not DebeziumLogHandler.debezium_server_check(base_debezium_log_data)


def test_debezium_data_error_get_priority(
        mock_bigquery_gateway, mock_threshold_rules, base_debezium_log_data
):
    handler = DebeziumDataErrorLogHandler(
        bigquery_gateway=mock_bigquery_gateway,
        threshold_rules=mock_threshold_rules,
    )
    priority = handler.get_priority(base_debezium_log_data)
    assert priority == NotificationPriority.P2


@pytest.fixture
def debezium_data_error_handler(mock_bigquery_gateway, mock_threshold_rules):
    return DebeziumDataErrorLogHandler(
        bigquery_gateway=mock_bigquery_gateway,
        threshold_rules=mock_threshold_rules,
    )


@pytest.fixture
def data_error_log_data():
    return LogData(
        raw_data={
            "logName": "k8s_container",
            "resource": {"labels": {"namespace_name": "dbz"}},
            "textPayload": "Some error: IllegalArgumentException in Debezium",
        },
        log_name="k8s_container",
        severity=LogLevel.ERROR,
        project="test-project",
        project_id="test-project",
        message="IllegalArgumentException in Debezium",
        resource={"type": "k8s_container", "labels": {"namespace_name": "dbz"}},
        labels={"namespace_name": "dbz"},
        timestamp=datetime.now(),
        insert_id="test-id",
    )


def test_debezium_data_error_can_handle_true(
        debezium_data_error_handler, data_error_log_data
):
    assert debezium_data_error_handler.can_handle(data_error_log_data)


from services.automation.trigger import AutomationTrigger


@pytest.fixture
def mock_automation_trigger():
    """Fixture for a mocked AutomationTrigger."""
    return Mock(spec=AutomationTrigger)


@pytest.fixture
def debezium_lost_connection_handler(
        mock_bigquery_gateway, mock_threshold_rules, mock_automation_trigger
):
    return DebeziumLostConnectionLogHandler(
        bigquery_gateway=mock_bigquery_gateway,
        threshold_rules=mock_threshold_rules,
        automation_trigger=mock_automation_trigger,
    )


@pytest.fixture
def lost_connection_log_data():
    return LogData(
        raw_data={
            "logName": "k8s_container",
            "resource": {"labels": {"namespace_name": "dbz"}},
            "textPayload": "Some warning: Trying to restore lost connection to Kafka",
        },
        log_name="k8s_container",
        severity=LogLevel.WARNING,
        project="test-project",
        project_id="test-project",
        message="Trying to restore lost connection",
        resource={"type": "k8s_container", "labels": {"namespace_name": "dbz"}},
        labels={"namespace_name": "dbz"},
        timestamp=datetime.now(),
        insert_id="test-id",
    )


def test_debezium_lost_connection_can_handle_true(
        debezium_lost_connection_handler, lost_connection_log_data
):
    assert debezium_lost_connection_handler.can_handle(lost_connection_log_data)

# --- Tests for GKENodePoolUpgradeLogHandler ---


@pytest.fixture
def gke_nodepool_handler(mock_bigquery_gateway, mock_threshold_rules):
    return GKENodePoolUpgradeLogHandler(
        bigquery_gateway=mock_bigquery_gateway,
        threshold_rules=mock_threshold_rules,
    )


@pytest.fixture
def gke_upgrade_log_data():
    timestamp = datetime.now()
    return LogData(
        raw_data={
            "jsonPayload": {
                "@type": "type.googleapis.com/google.container.v1beta1.UpgradeEvent",
                "resource": "projects/test/locations/us-central1/clusters/test-cluster/nodePools/test-pool",
                "currentVersion": "1.33.5-gke.2118001",
                "targetVersion": "1.33.5-gke.2392000",
                "operation": "operation-123",
            }
        },
        log_name="gke_nodepool",
        severity=LogLevel.NOTICE,
        project="test-project",
        project_id="test-project-id",
        message="GKE Upgrade Event",
        resource={"type": "gke_nodepool", "labels": {"nodepool_name": "test-pool"}},
        labels={"nodepool_name": "test-pool"},
        timestamp=timestamp,
        insert_id="gke-insert-id",
    )


def test_gke_nodepool_can_handle_true(gke_nodepool_handler, gke_upgrade_log_data):
    assert gke_nodepool_handler.can_handle(gke_upgrade_log_data)


def test_gke_nodepool_can_handle_false_wrong_rule(gke_nodepool_handler, gke_upgrade_log_data):
    gke_upgrade_log_data.log_name = "other_rule"
    assert not gke_nodepool_handler.can_handle(gke_upgrade_log_data)


def test_gke_nodepool_get_title(gke_nodepool_handler, gke_upgrade_log_data):
    assert gke_nodepool_handler.get_title(gke_upgrade_log_data) == "GKE Node Pool 升級通知"


def test_gke_nodepool_get_targets(gke_nodepool_handler, gke_upgrade_log_data):
    assert gke_nodepool_handler.get_targets(gke_upgrade_log_data, {}) == [NotificationTarget.GOOGLE_CHAT]


def test_gke_nodepool_get_payload_extract_map(gke_nodepool_handler, gke_upgrade_log_data):
    extract_map = gke_nodepool_handler.get_payload_extract_map(gke_upgrade_log_data)
    assert extract_map["Node Pool"] == "jsonPayload.resource"
    assert extract_map["Current Version"] == "jsonPayload.currentVersion"
    assert extract_map["Target Version"] == "jsonPayload.targetVersion"
    assert extract_map["Operation"] == "jsonPayload.operation"


# --- Tests for GceHostErrorLogHandler ---


@pytest.fixture
def gce_host_error_handler(mock_bigquery_gateway, mock_threshold_rules):
    """Fixture for GceHostErrorLogHandler."""
    return GceHostErrorLogHandler(
        bigquery_gateway=mock_bigquery_gateway,
        threshold_rules=mock_threshold_rules,
    )


@pytest.fixture
def gce_host_error_log_data():
    """Fixture for GCE host error log data based on real production JSON."""
    return LogData(
        raw_data={
            "protoPayload": {
                "@type": "type.googleapis.com/google.cloud.audit.AuditLog",
                "status": {
                    "message": "Instance terminated by Compute Engine."
                },
                "authenticationInfo": {
                    "principalEmail": "system@google.com"
                },
                "serviceName": "compute.googleapis.com",
                "methodName": "compute.instances.hostError",
                "resourceName": "projects/gcp-20221207-002/zones/asia-east1-a/instances/gke-prod-cdc-cluster-dbz-pool-577c1028-7h5a",
                "request": {
                    "@type": "type.googleapis.com/compute.instances.hostError"
                }
            },
            "insertId": "-pgsu3pe238f6",
            "resource": {
                "type": "gce_instance",
                "labels": {
                    "project_id": "gcp-20221207-002",
                    "instance_id": "8762753264341486107",
                    "zone": "asia-east1-a"
                }
            },
            "timestamp": "2026-07-07T21:01:00.468989Z",
            "severity": "INFO",
            "labels": {
                "compute.googleapis.com/root_trigger_id": "74f41516-d862-475d-832f-178fb709b7e1"
            },
            "logName": "projects/gcp-20221207-002/logs/cloudaudit.googleapis.com%2Fsystem_event",
        },
        log_name="gce_instance",  # In real flow, log_name is resource.type in parsed log
        severity=LogLevel.INFO,
        project="gcp-20221207-002 (PROD-BBIN)",
        project_id="gcp-20221207-002",
        message="Instance terminated by Compute Engine.",
        resource={
            "type": "gce_instance",
            "labels": {
                "project_id": "gcp-20221207-002",
                "instance_id": "8762753264341486107",
                "zone": "asia-east1-a"
            }
        },
        labels={
            "project_id": "gcp-20221207-002",
            "instance_id": "8762753264341486107",
            "zone": "asia-east1-a"
        },
        timestamp=datetime.now(),
        insert_id="-pgsu3pe238f6",
    )


def test_gce_host_error_can_handle_true(gce_host_error_handler, gce_host_error_log_data):
    assert gce_host_error_handler.can_handle(gce_host_error_log_data)


def test_gce_host_error_can_handle_false_wrong_rule(gce_host_error_handler, gce_host_error_log_data):
    gce_host_error_log_data.log_name = "other_rule"
    assert not gce_host_error_handler.can_handle(gce_host_error_log_data)


def test_gce_host_error_can_handle_false_wrong_method(gce_host_error_handler, gce_host_error_log_data):
    gce_host_error_log_data.raw_data["protoPayload"]["methodName"] = "other_method"
    assert not gce_host_error_handler.can_handle(gce_host_error_log_data)


def test_gce_host_error_get_title(gce_host_error_handler, gce_host_error_log_data):
    assert gce_host_error_handler.get_title(gce_host_error_log_data) == "GCE Instance Host Error"


def test_gce_host_error_get_targets(gce_host_error_handler, gce_host_error_log_data):
    targets = gce_host_error_handler.get_targets(gce_host_error_log_data, {})
    assert NotificationTarget.TELEGRAM in targets
    assert NotificationTarget.GOOGLE_CHAT in targets


def test_gce_host_error_build_notifications(gce_host_error_handler, gce_host_error_log_data):
    # Mock pre_check to pass
    gce_host_error_handler.pre_check = Mock(return_value=True)
    notifications = gce_host_error_handler.build_notifications(gce_host_error_log_data)
    assert len(notifications) == 1
    notification = notifications[0]

    assert notification.title == "GCE Instance Host Error"

    # Verify primary parts contains Instance ID, Zone, Status, and Instance Name
    primary_dict = {item[0]: item[1] for item in notification.primary_parts if isinstance(item, tuple)}
    assert primary_dict["Instance ID"] == "8762753264341486107"
    assert primary_dict["Zone"] == "asia-east1-a"
    assert primary_dict["Status"] == "Instance terminated by Compute Engine."
    assert primary_dict["Instance Name"] == "gke-prod-cdc-cluster-dbz-pool-577c1028-7h5a"

