import re
from typing import Any

from domain.models import LogData
from domain.enums import NotificationPriority, NotificationTarget

from .default_handler import BaseLogHandler


class CustomErrorLogHandler(BaseLogHandler):
    def can_handle(self, data: LogData) -> bool:
        return isinstance(data, LogData)


class KafkaSecretAuditLogHandler(BaseLogHandler):
    """1. K8s Kafka Secret 稽核變更告警"""

    _KAFKA_METHOD_RE = re.compile(r".*(create|update|patch|delete|replace).*", re.IGNORECASE)
    _KAFKA_SECRET_RE = re.compile(r".*kafka.*", re.IGNORECASE)

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        proto = self._proto_payload(data)
        return (
                proto.get("serviceName") == "k8s.io"
                and bool(self._KAFKA_METHOD_RE.match(str(proto.get("methodName") or "")))
                and bool(self._KAFKA_SECRET_RE.match(str(proto.get("resourceName") or "")))
        )

    def get_title(self, data: LogData) -> str:
        proj = data.project_id or "unknown"
        method = self._proto_payload(data).get("methodName", "unknown")
        return f"[{proj}] 🔐 K8s Kafka Secret 異動: {method}"

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P1

    def get_primary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        proto = self._proto_payload(data)
        principal = (proto.get("authenticationInfo") or {}).get("principalEmail")
        return [
            ("專案 ID", data.project_id or data.project),
            ("觸發動作", proto.get("methodName")),
            ("資源名稱", proto.get("resourceName")),
            ("操作者", principal),
            ("時間", data.timestamp),
        ]


class GkeNodepoolUpgradeLogHandler(BaseLogHandler):
    """2. GKE Node Pool 更新告警"""

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        json_payload = self._json_payload(data)
        return json_payload.get("@type") == "type.googleapis.com/google.container.v1beta1.UpgradeEvent"

    def get_title(self, data: LogData) -> str:
        proj = data.project_id or "unknown"
        nodepool = self._get_label(data, "nodepool_name")
        return f"[{proj}] ⚠️ GKE Node Pool 更新: {nodepool}"

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P3

    def get_primary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        nodepool = self._get_label(data, "nodepool_name")
        return [
            ("專案 ID", data.project_id or data.project),
            ("Node Pool 名稱", nodepool),
            ("說明", "系統偵測到 Node Pool 升級或維護事件，請確認是否為預期維護作業。"),
            ("時間", data.timestamp),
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
        return (
                self._resource_type(data) == "gce_instance_group_manager"
                and "logs/cloudaudit.googleapis.com%2Factivity" in self._log_name(data)
                and method in self._TARGET_METHODS
        )

    def get_title(self, data: LogData) -> str:
        proj = data.project_id or "unknown"
        igm = self._get_label(data, "instance_group_manager_name", "nodepool_group")
        return f"[{proj}] 📊 GKE Node 數量異動: {igm}"

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P4

    def get_primary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        igm = self._get_label(data, "instance_group_manager_name", "nodepool_group")
        action = str(self._proto_payload(data).get("methodName") or "unknown")
        return [
            ("專案 ID", data.project_id or data.project),
            ("Node Pool Group", igm),
            ("觸發動作", action),
            ("說明", "叢集內 Node 數量發生變化，請確認是否為預期擴縮容或調整。"),
            ("時間", data.timestamp),
        ]


class GceHostErrorLogHandler(BaseLogHandler):
    """4. GCE 主機系統異常告警（hostError）"""

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        proto = self._proto_payload(data)
        return (
                self._resource_type(data) == "gce_instance"
                and "cloudaudit.googleapis.com/system_event" in self._log_name(data)
                and proto.get("methodName") == "compute.instances.hostError"
        )

    def get_title(self, data: LogData) -> str:
        proj = data.project_id or "unknown"
        instance_id = self._get_label(data, "instance_id")
        return f"[{proj}] ❌ GCE 主機異常 (hostError): {instance_id}"

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P4

    def get_primary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        instance_id = self._get_label(data, "instance_id")
        zone = self._get_label(data, "zone", "location")
        return [
            ("專案 ID", data.project_id or data.project),
            ("主機 ID", instance_id),
            ("可用區", zone),
            ("說明", "偵測到 GCE 實體主機異常事件（hostError），請確認主機狀態與工作負載移轉。"),
            ("時間", data.timestamp),
        ]


class K8sJobWarningLogHandler(BaseLogHandler):
    """5. K8s Job / CronJob WARNING 以上告警"""

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        json_payload = self._json_payload(data)
        involved = json_payload.get("involvedObject")
        return (
                self._resource_type(data) == "k8s_cluster"
                and isinstance(involved, dict)
                and involved.get("kind") == "Job"
                and self._severity_at_least(data, "WARNING")
        )

    def get_title(self, data: LogData) -> str:
        involved = self._json_payload(data).get("involvedObject") or {}
        ns = str(involved.get("namespace") or self._get_label(data, "namespace", "namespace_name"))
        job = str(involved.get("name") or self._get_label(data, "job_name"))
        return f" ❌ 數據中台 CronJob 失敗: {job} (Namespace: {ns})"

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P3

    def get_primary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        involved = self._json_payload(data).get("involvedObject") or {}
        ns = str(involved.get("namespace") or self._get_label(data, "namespace", "namespace_name"))
        job = str(involved.get("name") or self._get_label(data, "job_name"))
        return [
            ("專案 ID", data.project_id or data.project),
            ("命名空間", ns),
            ("排程名稱", job),
            ("當前狀況", "偵測到 CronJob 相關 Job 產生 WARNING 以上日誌，請至 Cloud Logging 檢查 Pod 錯誤日誌。"),
            ("時間", data.timestamp),
        ]


class GceOomKillerLogHandler(BaseLogHandler):
    """6. GCE / GKE Node Out of Memory 告警"""

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        if self._resource_type(data) != "gce_instance":
            return False
        json_msg = str(self._json_payload(data).get("message") or "")
        text_msg = self._text_payload(data)
        return ("Out of memory" in json_msg) or ("Out of memory" in text_msg)

    def get_title(self, data: LogData) -> str:
        proj = data.project_id or "unknown"
        instance_id = self._get_label(data, "instance_id")
        return f"[{proj}] 💥 GCE 記憶體不足 (Out of memory): {instance_id}"

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P1

    def get_primary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        instance_id = self._get_label(data, "instance_id")
        return [
            ("專案 ID", data.project_id or data.project),
            ("主機 ID", instance_id),
            ("說明", "主機日誌出現 Out of memory，請檢查記憶體使用率與被終止的行程。"),
            ("時間", data.timestamp),
        ]

    def get_secondary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        detail = self._truncate_detail(self._text_payload(data) or str(self._json_payload(data)))
        return [("OOM 日誌詳情", f"<pre><code>{detail}</code></pre>")]


class GkeKubeletErrorLogHandler(BaseLogHandler):
    """7. GKE 節點 Kubelet 異常錯誤告警"""

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        log_name = self._log_name(data)
        return (
                self._resource_type(data) == "k8s_node"
                and "/kubelet" in log_name
                and self._severity_at_least(data, "ERROR")
        )

    def get_title(self, data: LogData) -> str:
        node = self._get_label(data, "node_name")
        return f"❌ GKE Kubelet 異常: {node}"

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P1

    def get_primary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        node = self._get_label(data, "node_name")
        return [
            ("專案 ID", data.project_id or data.project),
            ("異常節點", node),
            (
                "當前狀況",
                "Kubelet 持續產生 Error 等級日誌，請檢查節點狀態（`kubectl get nodes`）與是否發生 OOM 或 Disk Pressure。",
            ),
            ("時間", data.timestamp),
        ]


class GkeKubeDnsErrorLogHandler(BaseLogHandler):
    """8. GKE CoreDNS/Kube-DNS 異常錯誤告警"""

    def can_handle(self, data: LogData) -> bool:
        if not isinstance(data, LogData):
            return False
        labels = self._labels(data)
        return (
                self._resource_type(data) == "k8s_container"
                and labels.get("namespace_name") == "kube-system"
                and labels.get("container_name") == "kubedns"
                and self._severity_at_least(data, "ERROR")
        )

    def get_title(self, data: LogData) -> str:
        pod = self._get_label(data, "pod_name")
        return f"❌ GKE kube-dns 異常: {pod}"

    def get_priority(self, data: LogData) -> NotificationPriority:
        return NotificationPriority.P1

    def get_primary_parts(self, data: LogData) -> list[tuple[str, Any] | str]:
        location = self._get_label(data, "location", "zone")
        namespace = self._get_label(data, "namespace_name", "namespace", default="kube-system")
        pod = self._get_label(data, "pod_name")
        return [
            ("專案 ID", data.project_id or data.project),
            ("位置", location),
            ("命名空間", namespace),
            ("異常 Pod", pod),
            (
                "風險說明",
                f"kube-dns/CoreDNS 異常可能影響叢集內 Service Discovery；建議執行 `kubectl logs -n {namespace} {pod}` 並檢查上游 DNS。",
            ),
            ("時間", data.timestamp),
        ]
