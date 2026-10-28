from abc import ABC, abstractmethod

from domain.models import BaseData, Notification


class RuleHandler(ABC):
    @abstractmethod
    def can_handle(self, data: BaseData) -> bool:
        ...

    def handle(self, data: BaseData) -> list[Notification]:
        if not self.pre_check(data):
            return []

        notifications = self.build_notifications(data)
        if notifications:
            self.post_process(data)

        return notifications

    def pre_check(self, data: BaseData) -> bool:
        return True

    @abstractmethod
    def build_notifications(self, data: BaseData) -> list[Notification]:
        ...

    def post_process(self, data: BaseData) -> None:
        pass
