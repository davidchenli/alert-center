from .handlers import CustomErrorLogHandler
from ..rule_registry import RuleRegistry


class LogRegistry(RuleRegistry):
    def __init__(self):
        default_handler = CustomErrorLogHandler()
        handlers = []
        super().__init__(default_handler, handlers)
