import structlog

from .rule_handler import RuleHandler

logger = structlog.get_logger()


class RuleRegistry:
    def __init__(self, default_handler: RuleHandler, handler_list: list[RuleHandler]) -> None:
        self._default_handler = default_handler
        self._handlers = handler_list

    def get_handlers(self) -> list[RuleHandler]:
        handlers = self._handlers.copy()
        handlers.append(self._default_handler)
        return handlers
