import base64
import json
from datetime import datetime, timezone
from typing import Any, Dict, List

import structlog
from cryptography import x509
from cryptography.hazmat.backends import default_backend
from google.api_core import exceptions as gcp_exceptions
from google.cloud import secretmanager

from common.config import Settings
from domain.models import PublishLogRequest
from repositories.publish_resource import PubSubPublisher

logger = structlog.get_logger()


class CertificateMonitor:
    _LOGGING_NAME = "certificate_monitor"
    _CHECK_DAYS = 60

    def __init__(
            self,
            settings: Settings,
            publisher: PubSubPublisher,
            product: str,
            monitor_project_id: str,
            monitor_chat_target: str,
    ) -> None:
        self._product = product
        self._project_id = monitor_project_id
        self._chat_target = monitor_chat_target
        self._topic_id = settings.topic_id
        self._publisher = publisher
        self._sm_client = secretmanager.SecretManagerServiceClient()

    @staticmethod
    def _decode_cert_payload(raw_bytes: bytes) -> bytes:
        return base64.b64decode(raw_bytes.strip())

    def scan_secret_manager_certs(self, warn_days: int | None = None) -> List[Dict[str, Any]]:
        threshold = warn_days if warn_days is not None else self._CHECK_DAYS

        target_secrets = [
            "kafka-sys-user-cert",
            f"data-platform-read-{self._product}-cert",
            f"data-platform-{self._product}-cert",
            f"data-report-user-{self._product}-cert",
            f"{self._product}-kafka-ca-cert",
        ]

        now = datetime.now(timezone.utc)
        alerts: List[Dict[str, Any]] = []

        for secret_name in target_secrets:
            version_path = f"projects/{self._project_id}/secrets/{secret_name}/versions/latest"
            try:
                response = self._sm_client.access_secret_version(
                    request={"name": version_path}
                )
                version_num = response.name.split("/")[-1]
                cert_pem = self._decode_cert_payload(response.payload.data)

                cert = x509.load_pem_x509_certificate(cert_pem, default_backend())
                not_after = cert.not_valid_after_utc
                days_left = (not_after - now).days

                if days_left <= threshold:
                    alerts.append(
                        {
                            "secret_name": secret_name,
                            "version": version_num,
                            "days_left": days_left,
                            "expiry_date_utc": not_after.strftime("%Y-%m-%d %H:%M:%S"),
                            "status": "EXPIRING",
                        }
                    )
            except gcp_exceptions.NotFound:
                alerts.append(
                    {
                        "secret_name": secret_name,
                        "error": "Secret or enabled version not found",
                        "status": "NOT_FOUND",
                    }
                )
            except gcp_exceptions.PermissionDenied:
                alerts.append(
                    {
                        "secret_name": secret_name,
                        "error": "Permission denied accessing secret version",
                        "status": "PERMISSION_DENIED",
                    }
                )
            except Exception as e:
                alerts.append(
                    {
                        "secret_name": secret_name,
                        "error": str(e),
                        "status": "PARSE_ERROR",
                    }
                )

        return alerts

    def send_alerts(self, alerts: List[Dict[str, Any]]) -> str:
        detail_lines = []
        for item in alerts:
            status = item.get("status", "UNKNOWN")
            name = item.get("secret_name", "N/A")
            if status == "EXPIRING":
                days = item.get("days_left", "N/A")
                expiry = item.get("expiry_date_utc", "N/A")
                detail_lines.append(
                    f"• [{status}] {name}\n"
                    f"  └ 剩餘天數: {days} 天 (到期日: {expiry} UTC)"
                )
            else:
                err = item.get("error", "Unknown error")
                detail_lines.append(
                    f"• [{status}] {name}\n"
                    f"  └ 原因: {err}"
                )

        payload_raw = {
            "service": self._LOGGING_NAME,
            "project_id": self._project_id,
            "tags": [self._product],
            "severity": "CRITICAL",
            "responders": ["sre-sysb"],
            "message": f"發現 {len(alerts)} 個 Secret Manager 憑證異常",
            "log": {
                "alert_count": len(alerts),
                "warn_threshold_days": self._CHECK_DAYS,
                "error_detail": "\n".join(detail_lines),
            },
            "notification_targets": ["google_chat"],
            "webhook": self._chat_target,
        }

        payload_dict = PublishLogRequest(**payload_raw).to_pubsub_payload()
        payload_bytes = json.dumps(payload_dict, ensure_ascii=False).encode("utf-8")
        return self._publisher.publish_message(
            topic_id=self._topic_id,
            data=payload_bytes,
        )

    def run(self) -> None:
        try:
            alerts = self.scan_secret_manager_certs()
            if not alerts:
                logger.info(
                    "All certificates are healthy",
                    product=self._product,
                    project_id=self._project_id,
                )
                return

            msg_id = self.send_alerts(alerts)
            logger.warning(
                "Published certificate alert",
                product=self._product,
                project_id=self._project_id,
                alert_count=len(alerts),
                message_id=msg_id,
            )
        except Exception as e:
            logger.exception(
                "Certificate monitor execution failed",
                product=self._product,
                project_id=self._project_id,
                error=str(e),
            )
            self.send_alerts(
                [
                    {
                        "secret_name": "SYSTEM_EXECUTION",
                        "error": str(e),
                        "status": "MONITOR_FAILED",
                    }
                ]
            )
            raise