from services.rule_handlers.log.customized_handlers import CustomErrorLogHandler
from services.rule_handlers.log.registry import LogRegistry


def test_get_all_handlers():
    registry = LogRegistry()
    handlers = registry.get_handlers()
    assert len(handlers) == 9
    assert isinstance(handlers[-1], CustomErrorLogHandler), "Default handler should be the last one"