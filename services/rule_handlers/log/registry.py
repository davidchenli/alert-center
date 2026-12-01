from ..rule_registry import RuleRegistry
from .customized_handlers import (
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


class LogRegistry(RuleRegistry):
    def __init__(self, handlers: list | None = None):
        default_handler = CustomErrorLogHandler()
        resolved_handlers = (
            handlers
            if handlers is not None
            else [
                KafkaSecretAuditLogHandler(),
                GceHostErrorLogHandler(),
                GceOomKillerLogHandler(),
                GkeNodepoolUpgradeLogHandler(),
                GceIgmActivityLogHandler(),
                K8sJobWarningLogHandler(),
                GkeKubeletErrorLogHandler(),
                GkeKubeDnsErrorLogHandler(),
            ]
        )
        super().__init__(default_handler, resolved_handlers)