import unittest
from unittest.mock import Mock

from audit_monitor_alert.services.rule_handlers.rule_registry import RuleRegistry


class TestRuleRegistry(unittest.TestCase):

    def test_registry_initialization_and_get_handlers(self):
        # 1. Setup mock handlers
        mock_default_handler = Mock()
        mock_handler1 = Mock()
        mock_handler2 = Mock()
        
        handler_list = [mock_handler1, mock_handler2]

        # 2. Instantiate RuleRegistry with the new signature
        registry = RuleRegistry(default_handler=mock_default_handler, handler_list=handler_list)

        # 3. Call get_handlers and verify the result
        final_handlers = registry.get_handlers()

        # 4. Assert the contents and order
        self.assertEqual(len(final_handlers), 3)
        self.assertIn(mock_handler1, final_handlers)
        self.assertIn(mock_handler2, final_handlers)
        self.assertEqual(final_handlers[-1], mock_default_handler, "Default handler should always be the last element")
        self.assertNotEqual(final_handlers[0], mock_default_handler, "Default handler should not be the first element")

