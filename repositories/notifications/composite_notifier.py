import structlog

from .notifier import Notifier
from domain.enums import NotificationTarget
from domain.models import Notification

logger = structlog.get_logger()


class CompositeNotifier(Notifier):
    def __init__(self, notifiers: list[Notifier]):
        self._notifiers_map: dict[NotificationTarget, Notifier] = {
            notifier.target_type: notifier for notifier in notifiers
        }
        logger.info("Composite notifier initialized", count=len(self._notifiers_map))

    @property
    def target_type(self) -> NotificationTarget:
        raise NotImplementedError

    def send(self, notification: Notification) -> bool:
        results = []

        for target in notification.targets:
            notifier = self._notifiers_map.get(target)

            if not notifier:
                logger.info(
                    "No notifier configured for target",
                    target=target.value,
                )
                continue

            try:
                result = notifier.send(notification)
                results.append(result)
            except Exception as e:
                logger.exception(
                    "Error in notifier",
                    notifier=notifier.__class__.__name__,
                    error=str(e),
                )
                results.append(False)

        success = all(results) if results else True
        if success:
            logger.info("All targeted notifications sent successfully")
        else:
            logger.warning("Some targeted notifications failed", success_count=sum(results),
                           target_count=len(notification.targets))

        return success
