import unittest
from unittest.mock import Mock

from services.rule_handlers.incident.registry import IncidentRegistry
from services.rule_handlers.incident import DefaultIncidentHandler


class TestIncidentRegistry(unittest.TestCase):

    def test_get_all_handlers(self):
        # 1. Create mocks for dependencies
        mock_bigquery_adapter = Mock()
        mock_automation_adapter = Mock()
        mock_settings = Mock()

        # 2. Instantiate the registry
        registry = IncidentRegistry(
            bigquery_adapter=mock_bigquery_adapter,
            automation_adapter=mock_automation_adapter,
            settings=mock_settings,
        )

        # 3. Get the handlers
        handlers = registry.get_handlers()

        # 4. Assertions
        self.assertEqual(len(handlers), 7)
        
        # Check that the last handler is the default one
        self.assertIsInstance(handlers[-1], DefaultIncidentHandler, "Default handler should be the last one")

        # Spot check a few other handlers to ensure they are instantiated
        handler_types = [type(h) for h in handlers]
        
        from services.rule_handlers.incident.wagers_amount import WagersAmountErrorHandler
        self.assertIn(WagersAmountErrorHandler, handler_types)

        from services.rule_handlers.incident.debezium_server import GkeLostConnectionHandler
        self.assertIn(GkeLostConnectionHandler, handler_types)

        from services.rule_handlers.incident.generic import AiTagJobErrorHandler
        self.assertIn(AiTagJobErrorHandler, handler_types)


