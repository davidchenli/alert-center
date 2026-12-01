import json
from datetime import datetime, timedelta, timezone
from typing import Any

from pydantic import ValidationError

from domain.enums import LogLevel, VTeamProject, WebHook
from domain.models import ApiData, BaseData, CustomPayload, IncidentData, LogData

TW_TIMEZONE = timezone(timedelta(hours=8))


class MessageParser:
    def __init__(self, env: str):
        self.env_info = env.upper()

    def parse(self, message_data: dict[str, Any]) -> BaseData:
        if "incident" in message_data:
            return self._parse_incident(message_data)
        if "service" in message_data:
            return self._parse_api(message_data)
        return self._parse_log(message_data)

    @staticmethod
    def to_tw_time(current_datetime: datetime) -> datetime:
        if current_datetime.tzinfo is None:
            current_datetime = current_datetime.replace(tzinfo=timezone.utc)
        return current_datetime.astimezone(TW_TIMEZONE)

    def _to_tw_from_iso(self, ts_value: Any) -> datetime:
        if not ts_value:
            return self.to_tw_time(datetime.now(timezone.utc))
        if isinstance(ts_value, datetime):
            return self.to_tw_time(ts_value)
        return self.to_tw_time(datetime.fromisoformat(str(ts_value)))

    def _to_tw_from_epoch(self, epoch_value: Any) -> datetime | None:
        if epoch_value is None:
            return None
        return self.to_tw_time(datetime.fromtimestamp(float(epoch_value), tz=timezone.utc))

    @staticmethod
    def _parse_severity(raw_severity: Any) -> LogLevel:
        if not raw_severity:
            return LogLevel.INFO
        severity_str = str(raw_severity).upper()
        try:
            return LogLevel(severity_str)
        except ValueError:
            return LogLevel.INFO

    @staticmethod
    def _parse_webhook(raw_webhook: Any) -> WebHook | None:
        if not raw_webhook:
            return None
        try:
            return WebHook(raw_webhook)
        except ValueError:
            return None

    @staticmethod
    def _extract_log_name(message_data: dict[str, Any], resource: dict[str, Any]) -> str | None:
        log_name = message_data.get("logName")
        if isinstance(log_name, str) and log_name:
            return log_name
        return resource.get("type")

    def _resolve_project(self, project_id: str | None) -> tuple[str | None, str]:
        project_info = ""
        vteam_name: str | None = None

        if project_id:
            for team in VTeamProject:
                for key, val in team.value.items():
                    if val == project_id:
                        project_info = key
                        vteam_name = team.name
                        break
                if vteam_name is not None:
                    break

        formatted_project = f"{project_id} ({self.env_info}/{project_info})"
        return vteam_name, formatted_project

    def _try_parse_custom_payload(self, payload_data: Any) -> CustomPayload | None:
        if not isinstance(payload_data, dict):
            return None
        try:
            return CustomPayload.model_validate(payload_data)
        except ValidationError:
            return None

    @staticmethod
    def _extract_log_message(message_data: dict[str, Any]) -> str:
        json_payload = message_data.get("jsonPayload")
        text_payload = message_data.get("textPayload")

        if isinstance(json_payload, dict):
            message_str = json.dumps(json_payload, indent=2, ensure_ascii=False)
            return f"<pre><code>{message_str}</code></pre>"
        if json_payload is not None:
            return str(json_payload)
        if text_payload is not None:
            return str(text_payload)
        return ""

    def _parse_api(self, message_data: dict[str, Any]) -> ApiData:
        severity = self._parse_severity(message_data.get("severity"))
        payload = message_data.get("payload")
        custom_payload = self._try_parse_custom_payload(payload)

        resource = message_data.get("resource") or {}
        project_id = message_data.get("project_id") or resource.get("labels", {}).get("project_id") or ""
        vteam_name, project = self._resolve_project(project_id)

        timestamp = self._to_tw_from_iso(message_data.get("timestamp"))
        webhook = self._parse_webhook(message_data.get("webhook"))

        return ApiData(
            raw_data=message_data,
            vteam=vteam_name,
            service=message_data.get("service"),
            severity=severity,
            project=project,
            project_id=project_id,
            resource=resource,
            labels=message_data.get("labels") or {},
            timestamp=str(timestamp),
            webhook=webhook,
            title=message_data.get("title", ""),
            payload=custom_payload,
        )

    def _parse_incident(self, message_data: dict[str, Any]) -> IncidentData:
        incident = message_data["incident"]
        summary = incident.get("summary", "")
        severity = self._parse_severity(incident.get("severity"))

        resource = incident.get("resource") or {}
        metric = incident.get("metric") or {}
        metric_labels = metric.get("labels") or {}
        documentation = incident.get("documentation") or {}

        project_id = resource.get("labels", {}).get("project_id")
        vteam_name, project = self._resolve_project(project_id)

        start_timestamp = self._to_tw_from_epoch(incident.get("started_at"))
        end_timestamp = self._to_tw_from_epoch(incident.get("ended_at"))

        return IncidentData(
            raw_data=incident,
            vteam=vteam_name,
            policy_name=incident.get("policy_name"),
            state=incident.get("state"),
            severity=severity,
            project=project,
            project_id=project_id,
            summary=summary,
            resource=resource,
            labels=metric_labels,
            start_timestamp=start_timestamp,
            end_timestamp=end_timestamp,
            url=incident.get("url"),
            subject=documentation.get("subject"),
            documentation=documentation.get("content"),
            observed_value=metric_labels.get("value"),
        )

    def _parse_log(self, message_data: dict[str, Any]) -> LogData:
        severity = self._parse_severity(message_data.get("severity"))
        message = self._extract_log_message(message_data)

        resource = message_data.get("resource") or {}
        resource_labels = resource.get("labels") or {}
        project_id = resource_labels.get("project_id") or message_data.get("project_id")
        vteam_name, project = self._resolve_project(project_id)

        log_name = self._extract_log_name(message_data, resource)
        timestamp = self._to_tw_from_iso(message_data.get("timestamp"))

        return LogData(
            raw_data=message_data,
            log_name=log_name,
            severity=severity,
            vteam=vteam_name,
            project=project,
            project_id=project_id,
            message=message,
            resource=resource,
            labels=resource_labels,
            timestamp=timestamp,
            insert_id=message_data.get("insertId"),
        )