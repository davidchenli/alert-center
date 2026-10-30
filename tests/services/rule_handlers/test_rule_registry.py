import unittest
from unittest.mock import Mock

from services.rule_handlers.rule_registry import RuleRegistry


class TestRuleRegistry(unittest.TestCase):

    def test_registry_initialization_and_get_handlers(self):
        mock_default_handler = Mock()
        mock_handler1 = Mock()
        mock_handler2 = Mock()

        handler_list = [mock_handler1, mock_handler2]
        registry = RuleRegistry(default_handler=mock_default_handler, handler_list=handler_list)
        final_handlers = registry.get_handlers()
        self.assertEqual(len(final_handlers), 3)
        self.assertIn(mock_handler1, final_handlers)
        self.assertIn(mock_handler2, final_handlers)
        self.assertEqual(final_handlers[-1], mock_default_handler, "Default handler should always be the last element")
        self.assertNotEqual(final_handlers[0], mock_default_handler, "Default handler should not be the first element")
