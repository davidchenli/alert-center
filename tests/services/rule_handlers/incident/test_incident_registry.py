import unittest
from unittest.mock import Mock

from services.rule_handlers.incident.registry import IncidentRegistry
from services.rule_handlers.incident.handlers import DefaultIncidentHandler


class TestIncidentRegistry(unittest.TestCase):

    def test_get_all_handlers(self):
        registry = IncidentRegistry()
        handlers = registry.get_handlers()
        self.assertEqual(len(handlers), 1)
        self.assertIsInstance(handlers[-1], DefaultIncidentHandler, "Default handler should be the last one")
