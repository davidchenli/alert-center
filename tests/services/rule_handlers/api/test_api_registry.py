from services.rule_handlers.api.handlers import CustomErrorLogHandler
from services.rule_handlers.api.registry import APIRegistry


def test_get_all_handlers():
    registry = APIRegistry()
    handlers = registry.get_handlers()
    assert len(handlers) == 1
    assert isinstance(handlers[-1], CustomErrorLogHandler), "Default handler should be the last one"