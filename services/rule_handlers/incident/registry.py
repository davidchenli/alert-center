from .handlers import DefaultIncidentHandler
from ..rule_registry import RuleRegistry


class IncidentRegistry(RuleRegistry):
    def __init__(self):
        default_handler = DefaultIncidentHandler()
        handlers = []
        super().__init__(default_handler, handlers)
