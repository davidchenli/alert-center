import inspect
from datetime import datetime, timezone
from typing import Any
from urllib.parse import unquote
import pytest

from common.config import Settings
from domain.enums import (
    Department,
    LogLevel,
    NotificationPriority,
    NotificationTarget,
    ResponderTag,
    VTeamTag,
    WebHook,
)
from domain.models import LogData, Notification

from services.rule_handlers.log.default_handler import BaseLogHandler, get_value_from_path
from services.rule_handlers.log.customized_handlers import (
    CustomErrorLogHandler,
    GceHostErrorLogHandler,
    GceIgmActivityLogHandler,
    GceOomKillerLogHandler,
    GkeKubeDnsErrorLogHandler,
    GkeKubeletErrorLogHandler,
    GkeNodepoolUpgradeLogHandler,
    KafkaSecretAuditLogHandler,
    K8sJobWarningLogHandler,
)


class ConcreteDefaultHandler(BaseLogHandler):
    """用於測試 BaseLogHandler 預設行為的具體子類別。"""

    def can_handle(self, data: LogData) -> bool:
        return isinstance(data, LogData)


def build_log_data(
    *,
    severity: LogLevel | None = LogLevel.INFO,
    project: str = "demo-proj",
    project_id: str = "demo-proj",
    timestamp: Any = None,
    log_name: str = "projects/demo-proj/logs/default",
    resource: dict[str, Any] | None = None,
    labels: dict[str, Any] | None = None,
    raw_data: dict[str, Any] | None = None,
    message: str = "",
    insert_id: str = "ins-001",
    vteam: str = "SRE",
) -> LogData:
    raw = dict(raw_data or {})
    if "timestamp" not in raw:
        raw["timestamp"] = "2026-12-03T11:00:00Z"

    all_values: dict[str, Any] = {
        "log_name": log_name,
        "message": message if message is not None else "",
        "timestamp": timestamp if timestamp is not None else datetime(2026, 12, 3, 11, 0, tzinfo=timezone.utc),
        "insert_id": insert_id,
        "vteam": vteam,
        "project": project,
        "project_id": project_id,
        "severity": severity,
        "resource": resource if resource is not None else {},
        "labels": labels if labels is not None else {},
        "raw_data": raw,
    }

    init_params = inspect.signature(LogData.__init__).parameters
    accepts_kwargs = any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in init_params.values()
    )

    init_kwargs: dict[str, Any] = {}
    if accepts_kwargs:
        init_kwargs.update(all_values)
    else:
        for name, param in init_params.items():
            if name == "self":
                continue
            if name in all_values:
                init_kwargs[name] = all_values[name]
            elif param.default is inspect.Parameter.empty:
                # 若 BaseData 有其他無預設值的必填欄位，給合理空值避免 TypeError
                init_kwargs[name] = "" if param.annotation is str else None

    instance = LogData(**init_kwargs)

    # 確保測試所需的屬性即使不在 BaseData __init__ 簽名中也能被讀取
    for attr, val in all_values.items():
        if attr == "rule_name":
            continue
        try:
            setattr(instance, attr, val)
        except AttributeError:
            pass

    return instance


@pytest.fixture(autouse=True)
def _mock_webhook(monkeypatch):
    """避免測試環境因 Settings webhook key 缺失而失敗。"""
    default_webhook = next(iter(WebHook))
    monkeypatch.setattr(Settings, "google_chat_webhook_url", default_webhook.name, raising=False)
    monkeypatch.setattr(BaseLogHandler, "get_webhook_url", lambda self, data: default_webhook)


# =====================================================================
# 1. Default (BaseLogHandler & get_value_from_path) 單元測試
# =====================================================================

class TestGetValueFromPath:
    def test_valid_nested_path(self):
        doc = {"a": {"b": {"c": "ok"}}}
        assert get_value_from_path(doc, "a.b.c") == "ok"

    def test_missing_or_invalid_inputs(self):
        assert get_value_from_path(None, "a.b") is None
        assert get_value_from_path({"a": "not-dict"}, "a.b") is None
        assert get_value_from_path({"a": {}}, "") is None
        assert get_value_from_path("not-dict", "a") is None  # type: ignore[arg-type]


class TestBaseLogHandler:
    def test_severity_at_least(self):
        handler = ConcreteDefaultHandler()
        warn_data = build_log_data(severity=LogLevel.WARNING)
        err_data = build_log_data(severity=LogLevel.ERROR)

        assert handler._severity_at_least(warn_data, "WARNING") is True
        assert handler._severity_at_least(warn_data, "ERROR") is False
        assert handler._severity_at_least(err_data, "WARNING") is True
        assert handler._severity_at_least(err_data, "UNKNOWN_LEVEL") is False

    def test_truncate_detail(self):
        handler = ConcreteDefaultHandler()
        short_text = "x" * 100
        assert handler._truncate_detail(short_text) == short_text

        long_text = "y" * (BaseLogHandler._MAX_DETAIL_LENGTH + 50)
        truncated = handler._truncate_detail(long_text)
        assert len(truncated) > BaseLogHandler._MAX_DETAIL_LENGTH
        assert "truncated, view full log in GCP" in truncated

    def test_get_label_falls_back_to_json_payload_and_skips_blank(self):
        handler = ConcreteDefaultHandler()
        data = build_log_data(
            labels={"nodepool_name": "   "},
            raw_data={"jsonPayload": {"nodepool_name": "fallback-pool"}},
        )
        assert handler._get_label(data, "nodepool_name", default="default-pool") == "fallback-pool"
        assert handler._get_label(data, "missing_key", default="default-pool") == "default-pool"

    def test_get_links_builds_encoded_gcp_console_url(self):
        handler = ConcreteDefaultHandler()
        data = build_log_data(
            project_id="my-gcp-proj",
            insert_id="abc-123",
            raw_data={"timestamp": "2026-12-03T11:00:00Z"},
        )
        links = handler._get_links(data)
        assert len(links) == 1
        label, url = links[0]
        assert label == "URL"
        assert url.startswith("https://console.cloud.google.com/logs/query;query=")
        assert url.endswith("?project=my-gcp-proj")
        decoded = unquote(url)
        assert 'insertId="abc-123"' in decoded
        assert 'timestamp="2026-12-03T11:00:00Z"' in decoded

    def test_get_tags_includes_sre_and_valid_vteam_without_duplicates(self):
        handler = ConcreteDefaultHandler()
        vteam_name = next(iter(VTeamTag.__members__))
        expected_vteam_val = VTeamTag[vteam_name].value
        expected_sre_val = ResponderTag[Department.SRE.name].value

        data = build_log_data(vteam=vteam_name)
        tags = handler.get_tags(data)
        assert expected_sre_val in tags
        assert expected_vteam_val in tags
        assert tags.count(expected_vteam_val) == 1

    def test_build_notifications_skips_when_cannot_handle_or_no_targets(self):
        class RejectHandler(BaseLogHandler):
            def can_handle(self, data: LogData) -> bool:
                return False

        class EmptyTargetHandler(ConcreteDefaultHandler):
            def get_targets(self, data: LogData) -> list[NotificationTarget]:
                return []

        sample = build_log_data()
        assert RejectHandler().build_notifications(sample) == []
        assert EmptyTargetHandler().build_notifications(sample) == []

    def test_build_notifications_success_default_fields(self):
        handler = ConcreteDefaultHandler()
        data = build_log_data(
            severity=LogLevel.CRITICAL,
            log_name="projects/demo-proj/logs/app",
            resource={"type": "gce_instance"},
            labels={"env": "qa"},
            message="disk full",
        )
        notifications = handler.build_notifications(data)
        assert len(notifications) == 1
        notif = notifications[0]
        assert isinstance(notif, Notification)
        assert notif.priority == NotificationPriority.P1
        assert notif.targets == [NotificationTarget.GOOGLE_CHAT]
        primary = dict(notif.primary_parts)
        assert primary["Severity"] == LogLevel.CRITICAL.value
        assert primary["Project"] == "demo-proj"
        assert primary["Message"] == "disk full"
        secondary = dict(notif.secondary_parts)
        assert secondary["Rule Name"] == "projects/demo-proj/logs/app"
        assert secondary["Resource"] == "gce_instance"
        assert secondary["env"] == "qa"


# =====================================================================
# 2. Custom Handlers 單元測試
# =====================================================================

class TestCustomHandlers:
    def test_custom_error_log_handler(self):
        handler = CustomErrorLogHandler()
        assert handler.can_handle(build_log_data()) is True
        assert handler.can_handle("not-log-data") is False  # type: ignore[arg-type]

    @pytest.mark.parametrize(
        "method_name,resource_name,expected",
        [
            ("io.k8s.core.v1.secrets.patch", "core/v1/namespaces/kafka/secrets/kafka-cred", True),
            ("io.k8s.core.v1.secrets.update", "core/v1/namespaces/kafka/secrets/app-bbin-dev", True),
            ("io.k8s.core.v1.secrets.delete", "core/v1/namespaces/kafka/secrets/worker-xc-prod", True),
            ("io.k8s.core.v1.secrets.get", "core/v1/namespaces/kafka/secrets/kafka-cred", False),
            ("io.k8s.core.v1.secrets.patch", "core/v1/namespaces/default/secrets/kafka-cred", False),
            ("io.k8s.core.v1.secrets.patch", "core/v1/namespaces/kafka/secrets/other-staging", False),
        ],
    )
    def test_kafka_secret_audit_handler(self, method_name, resource_name, expected):
        handler = KafkaSecretAuditLogHandler()
        data = build_log_data(
            severity=LogLevel.INFO,
            raw_data={
                "protoPayload": {
                    "serviceName": "k8s.io",
                    "methodName": method_name,
                    "resourceName": resource_name,
                    "authenticationInfo": {"principalEmail": "deployer@example.com"},
                }
            },
        )
        assert handler.can_handle(data) is expected
        notifications = handler.build_notifications(data)
        if expected:
            assert len(notifications) == 1
            notif = notifications[0]
            assert notif.priority == NotificationPriority.P3
            assert notif.title == "[INFO] K8s Kafka Secret 異動"
            primary = dict(notif.primary_parts)
            assert primary["Method"] == method_name
            assert primary["Resource"] == resource_name
            assert primary["Trigger"] == "deployer@example.com"
        else:
            assert notifications == []

    def test_kafka_secret_audit_handler_null_auth_info_safe(self):
        handler = KafkaSecretAuditLogHandler()
        data = build_log_data(
            raw_data={
                "protoPayload": {
                    "serviceName": "k8s.io",
                    "methodName": "io.k8s.core.v1.secrets.update",
                    "resourceName": "core/v1/namespaces/kafka/secrets/kafka-cfg",
                    "authenticationInfo": None,
                }
            }
        )
        primary = dict(handler.get_primary_parts(data))
        assert primary.get("Trigger") is None

    def test_gke_nodepool_upgrade_handler(self):
        handler = GkeNodepoolUpgradeLogHandler()
        data = build_log_data(
            severity=LogLevel.INFO,
            labels={"nodepool_name": "pool-kafka"},
            raw_data={
                "jsonPayload": {"@type": "type.googleapis.com/google.container.v1beta1.UpgradeEvent"},
            },
        )
        notif = handler.build_notifications(data)[0]
        assert notif.priority == NotificationPriority.P4
        assert notif.title == "[INFO] GKE Node Pool 更新 pool-kafka"
        assert dict(notif.primary_parts)["NodePool"] == "pool-kafka"

    @pytest.mark.parametrize(
        "method_name,expected",
        [
            ("v1.compute.instanceGroupManagers.createInstances", True),
            ("v1.compute.instanceGroupManagers.deleteInstances", True),
            ("v1.compute.instanceGroupManagers.resize", True),
            ("v1.compute.instanceGroupManagers.patch", False),
        ],
    )
    def test_gce_igm_activity_handler(self, method_name, expected):
        handler = GceIgmActivityLogHandler()
        data = build_log_data(
            severity=LogLevel.INFO,
            log_name="projects/demo-proj/logs/cloudaudit.googleapis.com%2Factivity",
            resource={"type": "gce_instance_group_manager"},
            labels={"instance_group_manager_name": "gke-igm-01"},
            raw_data={"protoPayload": {"methodName": method_name}},
        )
        assert handler.can_handle(data) is expected
        if expected:
            notif = handler.build_notifications(data)[0]
            assert notif.priority == NotificationPriority.P4
            assert notif.title == "[INFO] GKE Node 數量異動 gke-igm-01"
            primary = dict(notif.primary_parts)
            assert primary["NodePool"] == "gke-igm-01"
            assert primary["Trigger"] == method_name

    @pytest.mark.parametrize(
        "log_name",
        [
            "projects/demo-proj/logs/cloudaudit.googleapis.com/system_event",
            "projects/demo-proj/logs/cloudaudit.googleapis.com%2Fsystem_event",
        ],
    )
    def test_gce_host_error_handler(self, log_name):
        handler = GceHostErrorLogHandler()
        data = build_log_data(
            severity=LogLevel.ERROR,
            log_name=log_name,
            resource={"type": "gce_instance"},
            labels={"instance_id": "11223344", "zone": "asia-east1-b"},
            raw_data={"protoPayload": {"methodName": "compute.instances.hostError"}},
        )
        notif = handler.build_notifications(data)[0]
        assert notif.priority == NotificationPriority.P4
        assert notif.title == "[ERROR] GCE 主機異常 (hostError) 11223344"
        primary = dict(notif.primary_parts)
        assert primary["Instance_ID"] == "11223344"
        assert primary["Zone"] == "asia-east1-b"

    @pytest.mark.parametrize(
        "severity,involved,expected",
        [
            (LogLevel.WARNING, {"kind": "Job", "namespace": "data-platform", "name": "etl-hourly"}, True),
            (LogLevel.ERROR, {"kind": "Job", "namespace": "data-platform", "name": "etl-hourly"}, True),
            (LogLevel.INFO, {"kind": "Job", "namespace": "data-platform", "name": "etl-hourly"}, False),
            (LogLevel.ERROR, {"kind": "Pod", "namespace": "data-platform", "name": "etl-pod"}, False),
            (LogLevel.ERROR, None, False),
        ],
    )
    def test_k8s_job_warning_handler(self, severity, involved, expected):
        handler = K8sJobWarningLogHandler()
        data = build_log_data(
            severity=severity,
            resource={"type": "k8s_cluster"},
            raw_data={"jsonPayload": {"involvedObject": involved}},
        )
        assert handler.can_handle(data) is expected
        if expected:
            notif = handler.build_notifications(data)[0]
            assert notif.priority == NotificationPriority.P3
            assert notif.title == "數據中台 CronJob 失敗: etl-hourly (Namespace: data-platform)"
            primary = dict(notif.primary_parts)
            assert primary["Namespace"] == "data-platform"
            assert primary["Job"] == "etl-hourly"

    @pytest.mark.parametrize(
        "res_type,json_msg,text_msg,reason,involved_name,expected",
        [
            ("gce_instance", "Out of memory: Kill process 4242", "", None, None, True),
            ("gce_instance", "", "Out of memory in node", None, None, True),
            ("gce_instance", "all good", "normal log", None, None, False),
            (
                    "k8s_node",
                    "Memory cgroup out of memory: Killed process 302453",
                    "",
                    "OOMKilling",
                    "gke-dev-cdc-cluster-broker-pool-e9334447-evv3",
                    True,
            ),
            ("k8s_container", "Container killed due to OOMKilled", "", None, None, True),
            ("k8s_node", "normal node log", "", None, None, False),
        ],
    )
    def test_gce_oom_killer_handler(
            self, res_type, json_msg, text_msg, reason, involved_name, expected
    ):
        handler = GceOomKillerLogHandler()
        json_payload: dict[str, Any] = {"message": json_msg}
        if reason:
            json_payload["reason"] = reason
        if involved_name:
            json_payload["involvedObject"] = {"kind": "Node", "name": involved_name}

        raw: dict[str, Any] = {"jsonPayload": json_payload}
        if text_msg:
            raw["textPayload"] = text_msg

        expected_target = involved_name or "gce-oom-1"
        data = build_log_data(
            severity=LogLevel.ERROR,
            resource={"type": res_type},
            labels={"instance_id": "gce-oom-1", "zone": "asia-east1-a"},
            raw_data=raw,
            message=text_msg,
        )
        assert handler.can_handle(data) is expected
        if expected:
            notif = handler.build_notifications(data)[0]
            assert notif.priority == NotificationPriority.P1
            assert notif.title == f"[ERROR] OOM 告警 {expected_target}"
            primary = dict(notif.primary_parts)
            assert primary["Target"] == expected_target
            assert primary["Zone"] == "asia-east1-a"
            if reason:
                assert primary["Reason"] == reason
            assert any("OOM 日誌詳情" in str(item) for item in notif.secondary_parts)
        else:
            assert handler.build_notifications(data) == []

    def test_gke_kubelet_error_handler(self):
        handler = GkeKubeletErrorLogHandler()
        err_data = build_log_data(
            severity=LogLevel.ERROR,
            log_name="projects/demo-proj/logs/kubelet",
            resource={"type": "k8s_node"},
            labels={"node_name": "gke-node-01"},
        )
        warn_data = build_log_data(
            severity=LogLevel.WARNING,
            log_name="projects/demo-proj/logs/kubelet",
            resource={"type": "k8s_node"},
            labels={"node_name": "gke-node-01"},
        )
        notif = handler.build_notifications(err_data)[0]
        assert notif.priority == NotificationPriority.P1
        assert notif.title == "[ERROR] GKE Kubelet 異常 gke-node-01"
        assert dict(notif.primary_parts)["Node"] == "gke-node-01"
        assert handler.build_notifications(warn_data) == []

    @pytest.mark.parametrize(
        "container_name,severity,expected",
        [
            ("kubedns", LogLevel.ERROR, True),
            ("coredns", LogLevel.ERROR, True),
            ("coredns", LogLevel.WARNING, False),
            ("kube-proxy", LogLevel.ERROR, False),
        ],
    )
    def test_gke_kube_dns_error_handler(self, container_name, severity, expected):
        handler = GkeKubeDnsErrorLogHandler()
        data = build_log_data(
            severity=severity,
            project="demo-proj",
            resource={"type": "k8s_container"},
            labels={
                "namespace_name": "kube-system",
                "container_name": container_name,
                "pod_name": f"{container_name}-pod-1",
                "location": "asia-east1",
            },
        )
        assert handler.can_handle(data) is expected
        if expected:
            notif = handler.build_notifications(data)[0]
            assert notif.priority == NotificationPriority.P1
            assert notif.title == f"[ERROR] GKE kube-dns 異常 {container_name}-pod-1"
            primary = dict(notif.primary_parts)
            assert primary["Project"] == "demo-proj"
            assert primary["Location"] == "asia-east1"
            assert primary["Namespace"] == "kube-system"
            assert primary["Pod"] == f"{container_name}-pod-1"
            assert f"kubectl logs -n kube-system {container_name}-pod-1" in primary["Information"]