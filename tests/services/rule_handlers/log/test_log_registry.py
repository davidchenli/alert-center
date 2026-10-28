from unittest.mock import Mock

from repositories.gateways.analytics_gateway import AnalyticsGateway
from services.automation.trigger import AutomationTrigger
from services.rule_handlers.log.custom_error_handlers import (
    CustomErrorLogHandler,
)
from services.rule_handlers.log.handlers import (
    DefaultLogHandler,
    BigQueryJobErrorLogHandler,
    IAMPermissionChangeLogHandler,
    DebeziumDataErrorLogHandler,
    DebeziumLostConnectionLogHandler,
    GKENodePoolUpgradeLogHandler,
    GceHostErrorLogHandler,
)
from services.rule_handlers.log.registry import LogRegistry


def test_get_all_handlers():
    # 1. Instantiate the registry
    mock_gateway = Mock(spec=AnalyticsGateway)
    mock_gateway.get_active_threshold_rules.return_value = []
    mock_trigger = Mock(spec=AutomationTrigger)
    registry = LogRegistry(bigquery_gateway=mock_gateway, automation_trigger=mock_trigger)

    # 2. Get the handlers
    handlers = registry.get_handlers()

    # 3. Assertions
    # There are 9 specific handlers + 1 default handler = 10 total
    assert len(handlers) == 10

    # Check that the last handler is the default one
    assert isinstance(handlers[-1], DefaultLogHandler), "Default handler should be the last one"

    # Check that the specific handlers are present
    handler_types = [type(h) for h in handlers]
    assert BigQueryJobErrorLogHandler in handler_types
    assert CustomErrorLogHandler in handler_types
    assert IAMPermissionChangeLogHandler in handler_types
    assert DebeziumDataErrorLogHandler in handler_types
    assert DebeziumLostConnectionLogHandler in handler_types
    assert GKENodePoolUpgradeLogHandler in handler_types
    assert GceHostErrorLogHandler in handler_types
