from datetime import datetime, timezone, timedelta
from typing import Any

from pydantic import ValidationError

from domain.enums import LogLevel
from domain.models import BaseData, CustomPayload, IncidentData, LogData


class MessageParser:
    def __init__(self, env: str):
        self.project_info = f"{env.upper()}"
        self.env = env

    def parse(self, message_data: dict[str, Any]) -> BaseData:
        if "incident" in message_data:
            return self._parse_incident(message_data)
        else:
            return self._parse_log(message_data)

    @staticmethod
    def to_tw_time(current_datetime: datetime) -> datetime:
        return current_datetime.astimezone(timezone(timedelta(hours=8)))

    def _parse_log(self, message_data: dict[str, Any]) -> LogData:
        severity_str = message_data.get("severity", "INFO").upper()
        try:
            severity = LogLevel(severity_str)
        except ValueError:
            severity = LogLevel.INFO

        payload = message_data["payload"]
        custom_payload = self._try_parse_custom_payload(payload)

        project_id = message_data.get("project_id", "")
        project = f"{project_id} ({self.project_info})"

        timestamp = self.to_tw_time(
            datetime.fromisoformat(message_data.get("timestamp", datetime.now(timezone.utc).isoformat())))

        return LogData(
            raw_data=message_data,
            env= message_data.get("env"),
            service=message_data.get("service"),
            severity=severity,
            project=project,
            project_id=project_id,
            resource=message_data.get("resource", {}),
            labels=message_data.get("labels", {}),
            timestamp=str(timestamp),
            payload=custom_payload,
        )

    def _try_parse_custom_payload(self, payload_data: Any) -> CustomPayload | None:
        if not isinstance(payload_data, dict):
            return None

        try:
            custom_payload = CustomPayload.model_validate(payload_data)
            return custom_payload
        except ValidationError:
            return None

    def _parse_incident(self, message_data: dict[str, Any]) -> IncidentData:
        incident = message_data["incident"]
        summary = incident.get("summary", "")
        severity_str = incident.get("severity", "INFO").upper()
        try:
            severity = LogLevel(severity_str)
        except ValueError:
            severity = LogLevel.INFO

        project_id = incident.get("scoping_project_id")
        project = f"{project_id} ({self.project_info})"

        start_timestamp = self.to_tw_time(datetime.fromtimestamp(incident["started_at"])) if incident.get(
            "started_at") else None
        end_timestamp = self.to_tw_time(datetime.fromtimestamp(incident["ended_at"])) if incident.get(
            "ended_at") else None

        return IncidentData(
            raw_data=incident,
            policy_name=incident.get("policy_name"),
            state=incident.get("state"),
            severity=severity,
            project=project,
            project_id=project_id,
            summary=summary,
            resource=incident.get("resource", {}),
            labels=incident.get("metric", {}).get("labels", {}),
            start_timestamp=start_timestamp,
            end_timestamp=end_timestamp,
            url=incident.get("url"),
            documentation=incident.get("documentation", {}).get("content"),
            observed_value=incident.get("observed_value"),
        )
