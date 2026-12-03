import re
from typing import Any

from domain.enums import LogLevel, NotificationPriority
from domain.models import LogData
from .default_handler import BaseLogHandler


class CustomErrorLogHandler(BaseLogHandler):
    """Fallback 通用錯誤日誌處理器（建議置於 handler 清單最後）"""

    def can_handle(self, data: LogData) -> bool:
        return isinstance(data, LogData)


class KafkaSecretAuditLogHandler(BaseLogHandler):
    """1. K8s Kafka Secret 稽核變更告警"""

    _KAFKA_METHOD_RE = re.compile(r"(create|update|patch|delete|replace)", re.IGNORECASE)
    _KAFKA_SECRET_RE = re.compile(
        r".*/namespaces/kafka/secrets/(kafka-.*|.*-(bbin|bbgp|midori|xc)-(dev|qa|staging|prod))$",
        re.IGNORECASE,
    )

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        proto = self._proto_payload(data)
        method_name = str(proto.get("methodName") or "")
        resource_name = str(proto.get("resourceName") or "")
        return (
            proto.get("serviceName") == "k8s.io"
            and "secrets" in method_name.lower()
            and bool(self._KAFKA_METHOD_RE.search(method_name))
            and bool(self._KAFKA_SECRET_RE.search(resource_name))
        )

    def get_title(self, data: LogData) -> str:
        level = data.severity.value if data.severity else LogLevel.INFO.value
        return f"[{level.upper()}] K8s Kafka Secret 異動"

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P3

    @property
    def primary_extract_map(self) -> list:
        return [
            ("Method", lambda d: self._proto_payload(d).get("methodName")),
            ("Resource", lambda d: self._proto_payload(d).get("resourceName")),
            (
                "Trigger",
                lambda d: (
                    self._proto_payload(d).get("authenticationInfo").get("principalEmail")
                    if isinstance(self._proto_payload(d).get("authenticationInfo"), dict)
                    else None
                ),
            ),
        ]


class GkeNodepoolUpgradeLogHandler(BaseLogHandler):
    """2. GKE Node Pool 更新告警"""

    _UPGRADE_EVENT_TYPE = "type.googleapis.com/google.container.v1beta1.UpgradeEvent"

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        if self._json_payload(data).get("@type") != self._UPGRADE_EVENT_TYPE:
            return False
        nodepool = self._get_label(data, "nodepool_name", default="")
        return "etl" not in nodepool.lower()

    def get_title(self, data: LogData) -> str:
        level = data.severity.value if data.severity else LogLevel.INFO.value
        nodepool = self._get_label(data, "nodepool_name", default="")
        return f"[{level.upper()}] GKE Node Pool 更新 {nodepool}".strip()

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P4

    @property
    def primary_extract_map(self) -> list:
        return [
            ("NodePool", lambda d: self._get_label(d, "nodepool_name")),
            ("Information", lambda d: "系統偵測到 Node Pool 升級或維護事件，請確認是否為預期維護作業。"),
        ]


class GceIgmActivityLogHandler(BaseLogHandler):
    """3. GCE Instance Group Manager / GKE 節點數量異動告警"""

    _TARGET_METHODS = {
        "v1.compute.instanceGroupManagers.createInstances",
        "v1.compute.instanceGroupManagers.deleteInstances",
        "v1.compute.instanceGroupManagers.resize",
    }

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        proto = self._proto_payload(data)
        method = str(proto.get("methodName") or "")
        igm = self._get_label(data, "instance_group_manager_name", "nodepool_group", default="")
        res_name = str(proto.get("resourceName") or "")
        if "etl" in igm.lower() or "etl" in res_name.lower():
            return False
        return (
            self._resource_type(data) == "gce_instance_group_manager"
            and "logs/cloudaudit.googleapis.com%2Factivity" in (data.log_name or "")
            and method in self._TARGET_METHODS
        )

    def get_title(self, data: LogData) -> str:
        level = data.severity.value if data.severity else LogLevel.INFO.value
        igm = self._get_label(data, "instance_group_manager_name", "nodepool_group", default="")
        return f"[{level.upper()}] GKE Node 數量異動 {igm}".strip()

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P4

    @property
    def primary_extract_map(self) -> list:
        return [
            ("NodePool", lambda d: self._get_label(d, "instance_group_manager_name", "nodepool_group")),
            ("Trigger", lambda d: str(self._proto_payload(d).get("methodName") or "unknown")),
            ("Information", lambda d: "叢集內 Node 數量發生變化，請確認是否為預期擴縮容或調整。"),
        ]


class GceHostErrorLogHandler(BaseLogHandler):
    """4. GCE 主機系統異常告警（hostError）"""

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        proto = self._proto_payload(data)
        log_name = data.log_name or ""
        has_system_event_log = (
            "cloudaudit.googleapis.com/system_event" in log_name
            or "cloudaudit.googleapis.com%2Fsystem_event" in log_name
        )
        return (
            self._resource_type(data) == "gce_instance"
            and has_system_event_log
            and proto.get("methodName") == "compute.instances.hostError"
        )

    def get_title(self, data: LogData) -> str:
        level = data.severity.value if data.severity else LogLevel.INFO.value
        instance_id = self._get_label(data, "instance_id", default="")
        return f"[{level.upper()}] GCE 主機異常 (hostError) {instance_id}".strip()

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P4

    @property
    def primary_extract_map(self) -> list:
        return [
            ("Instance_ID", lambda d: self._get_label(d, "instance_id")),
            ("Zone", lambda d: self._get_label(d, "zone", "location")),
            ("Information", lambda d: "偵測到 GCE 實體主機異常事件（hostError），請確認主機狀態與工作負載移轉。"),
        ]


class K8sJobWarningLogHandler(BaseLogHandler):
    """5. K8s Job / CronJob WARNING 以上告警"""

    @classmethod
    def _involved_object(cls, data: LogData) -> dict[str, Any]:
        involved = cls._json_payload(data).get("involvedObject")
        return involved if isinstance(involved, dict) else {}

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        involved = self._involved_object(data)
        return (
            self._resource_type(data) == "k8s_cluster"
            and involved.get("kind") == "Job"
            and self._severity_at_least(data, "WARNING")
        )

    def get_title(self, data: LogData) -> str:
        involved = self._involved_object(data)
        ns = str(involved.get("namespace") or self._get_label(data, "namespace", "namespace_name"))
        name = str(involved.get("name") or self._get_label(data, "job_name"))
        return f"數據中台 CronJob 失敗: {name} (Namespace: {ns})"

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P3

    @property
    def primary_extract_map(self) -> list:
        return [
            ("Namespace", lambda d: self._involved_object(d).get("namespace")),
            ("Kind", lambda d: self._involved_object(d).get("kind")),
            ("Job", lambda d: self._involved_object(d).get("name")),
            ("Reason", lambda d: self._json_payload(d).get("reason")),
            (
                "Information",
                lambda d: "偵測到 CronJob 相關 Job 產生 WARNING 以上日誌，請至 Cloud Logging 檢查 Pod 錯誤日誌。",
            ),
        ]

    def get_secondary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        detail = self._truncate_detail(self._extract_error_message(data) or str(self._raw(data)))
        return [*super().get_secondary_parts(data), ("錯誤日誌", f"<pre><code>{detail}</code></pre>")]


class GceOomKillerLogHandler(BaseLogHandler):
    """6. GCE / GKE Node / Container Out of Memory 告警"""

    _OOM_KEYWORDS = ("out of memory", "oomkilled", "oomkilling")
    _ALLOWED_RESOURCES = {"gce_instance", "k8s_node", "k8s_cluster", "k8s_container"}

    @classmethod
    def _has_oom_signal(cls, data: LogData) -> bool:
        json_msg = str(cls._json_payload(data).get("message") or "").lower()
        reason = str(cls._json_payload(data).get("reason") or "").lower()
        text_msg = cls._text_payload(data).lower()
        combined = f"{json_msg}\n{reason}\n{text_msg}"
        return any(kw in combined for kw in cls._OOM_KEYWORDS)

    @classmethod
    def _target_name(cls, data: LogData) -> str:
        involved = cls._json_payload(data).get("involvedObject")
        if isinstance(involved, dict):
            name = involved.get("name")
            if name is not None and str(name).strip():
                return str(name).strip()
        labels = data.labels if isinstance(data.labels, dict) else {}
        for key in ("node_name", "instance_id"):
            val = labels.get(key)
            if val is not None and str(val).strip():
                return str(val).strip()
        return ""

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        if self._resource_type(data) not in self._ALLOWED_RESOURCES:
            return False
        return self._has_oom_signal(data)

    def get_title(self, data: LogData) -> str:
        level = data.severity.value if data.severity else LogLevel.INFO.value
        target = self._target_name(data)
        return f"[{level.upper()}] OOM 告警 {target}".strip()

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P1

    @property
    def primary_extract_map(self) -> list:
        return [
            ("Target", lambda d: self._target_name(d)),
            ("Reason", lambda d: self._json_payload(d).get("reason")),
            ("Zone", lambda d: self._get_label(d, "zone", "location")),
            ("Information", lambda d: "偵測到 Out of Memory / OOMKilled 事件，請檢查記憶體使用率與被終止的行程。"),
        ]

    def get_secondary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        detail = self._truncate_detail(self._extract_error_message(data) or str(self._json_payload(data)))
        return [*super().get_secondary_parts(data), ("OOM 日誌詳情", f"<pre><code>{detail}</code></pre>")]


class GkeKubeletErrorLogHandler(BaseLogHandler):
    """7. GKE 節點 Kubelet 異常錯誤告警"""

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        return (
            self._resource_type(data) == "k8s_node"
            and "/kubelet" in (data.log_name or "")
            and self._severity_at_least(data, "ERROR")
        )

    def get_title(self, data: LogData) -> str:
        level = data.severity.value if data.severity else LogLevel.INFO.value
        node = self._get_label(data, "node_name", default="")
        return f"[{level.upper()}] GKE Kubelet 異常 {node}".strip()

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P1

    @property
    def primary_extract_map(self) -> list:
        return [
            ("Node", lambda d: self._get_label(d, "node_name")),
            (
                "Information",
                lambda d: "Kubelet 持續產生 Error 等級日誌，請檢查節點狀態（`kubectl get nodes`）與是否發生 OOM 或 Disk Pressure。",
            ),
        ]

    def get_secondary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        detail = self._truncate_detail(self._extract_error_message(data))
        return [*super().get_secondary_parts(data), ("Kubelet 錯誤日誌", f"<pre><code>{detail}</code></pre>")]


class GkeKubeDnsErrorLogHandler(BaseLogHandler):
    """8. GKE CoreDNS/Kube-DNS 異常錯誤告警"""

    _DNS_CONTAINERS = {"kubedns", "coredns"}

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        return (
            self._resource_type(data) == "k8s_container"
            and self._get_label(data, "namespace_name", default="") == "kube-system"
            and self._get_label(data, "container_name", default="") in self._DNS_CONTAINERS
            and self._severity_at_least(data, "ERROR")
        )

    def get_title(self, data: LogData) -> str:
        level = data.severity.value if data.severity else LogLevel.INFO.value
        pod = self._get_label(data, "pod_name", default="")
        return f"[{level.upper()}] GKE kube-dns 異常 {pod}".strip()

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P1

    @property
    def primary_extract_map(self) -> list:
        return [
            ("Location", lambda d: self._get_label(d, "location", "zone")),
            ("Namespace", lambda d: self._get_label(d, "namespace_name", "namespace", default="kube-system")),
            ("Pod", lambda d: self._get_label(d, "pod_name")),
            (
                "Information",
                lambda d: (
                    f"kube-dns/CoreDNS 異常可能影響叢集內 Service Discovery；建議執行 "
                    f"`kubectl logs -n {self._get_label(d, 'namespace_name', 'namespace', default='kube-system')} "
                    f"{self._get_label(d, 'pod_name')}` 並檢查上游 DNS。"
                ),
            ),
        ]

    def get_secondary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        detail = self._truncate_detail(self._extract_error_message(data))
        return [*super().get_secondary_parts(data), ("DNS 錯誤日誌", f"<pre><code>{detail}</code></pre>")]