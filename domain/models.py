from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from .enums import DataType, LogLevel, NotificationPriority, NotificationTarget, WebHook


@dataclass
class BaseData(ABC):
    raw_data: dict[str, Any]
    project: str
    project_id: str
    severity: LogLevel
    resource: dict[str, Any]
    labels: dict[str, str]

    @property
    @abstractmethod
    def type(self) -> DataType:
        ...

    @property
    @abstractmethod
    def rule_name(self) -> str | None:
        ...


class CustomPayload(BaseModel):
    alias: str | None = None
    message: str | None = None
    log: dict = {}
    tags: list[str] = []
    notification_targets: list[NotificationTarget] | None = None
    responders: list[str] = []


@dataclass
class ApiData(BaseData):
    service: str
    payload: CustomPayload
    timestamp: str
    vteam: str
    title: str | None = None
    webhook: WebHook | None = None

    @property
    def type(self) -> DataType:
        return DataType.Api

    @property
    def rule_name(self) -> str | None:
        return self.service


@dataclass
class IncidentData(BaseData):
    policy_name: str
    state: str
    vteam: str
    summary: str | None
    start_timestamp: datetime | None
    end_timestamp: datetime | None
    url: str | None
    subject: str | None
    documentation: str | None
    observed_value: str | None


    @property
    def type(self) -> DataType:
        return DataType.Incident

    @property
    def rule_name(self) -> str | None:
        return self.policy_name

@dataclass
class LogData(BaseData):
    log_name: str
    message: str
    timestamp: datetime
    insert_id: str
    vteam: str

    @property
    def type(self) -> DataType:
        return DataType.Log

    @property
    def rule_name(self) -> str | None:
        return self.log_name

@dataclass
class Notification:
    title: str
    targets: list[NotificationTarget]
    primary_parts: list[tuple[str, Any] | str] = field(default_factory=list)
    secondary_parts: list[tuple[str, Any] | str] = field(default_factory=list)
    links: list[tuple[str, str]] | None = None
    priority: NotificationPriority = NotificationPriority.P3
    tags: list[str] = field(default_factory=list)
    alias: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    webhook: WebHook | None = None


@dataclass
class PubSubMessage:
    ack_id: str
    data: dict[str, Any]
    publish_time: datetime
    attributes: dict[str, str] = field(default_factory=dict)


class PublishLogRequest(BaseModel):
    service: str
    project_id: str
    severity: LogLevel

    message: str = None
    alias: str | None = None
    title: str | None = None
    webhook: WebHook | None = None
    log: dict[str, Any] = Field(default_factory=dict)
    notification_targets: list[NotificationTarget] | None = None
    responders: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)

    def to_pubsub_payload(self) -> dict[str, Any]:

        if not self.message:
            message = f"Log from service '{self.service}'"
        else:
            message = self.message

        custom_payload = CustomPayload(
            alias=self.alias,
            message=message,
            log=self.log,
            tags=self.tags,
            notification_targets=self.notification_targets,
            responders=self.responders,
        )

        return {
            "service": self.service,
            "project_id": self.project_id,
            "severity": self.severity,
            "title": self.title,
            "webhook": self.webhook,
            "payload": custom_payload.model_dump(mode="json"),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
