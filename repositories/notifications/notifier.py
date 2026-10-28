from abc import ABC, abstractmethod

from domain.enums import NotificationTarget
from domain.models import Notification


class Notifier(ABC):
    @property
    @abstractmethod
    def target_type(self) -> NotificationTarget:
        ...

    @abstractmethod
    def send(self, notification: Notification) -> bool:
        ...
