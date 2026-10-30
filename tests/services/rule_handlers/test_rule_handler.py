import unittest
from unittest.mock import Mock, patch

from domain.models import BaseData
from services.rule_handlers.rule_handler import RuleHandler


class ConcreteTestHandler(RuleHandler):
    def can_handle(self, data: BaseData) -> bool:
        return True

    def build_notifications(self, data: BaseData) -> list:
        pass

    def post_process(self, data: BaseData) -> None:
        pass


class TestRuleHandler(unittest.TestCase):

    def setUp(self):
        self.handler = ConcreteTestHandler()
        self.mock_data = Mock(spec=BaseData)

    @patch.object(ConcreteTestHandler, 'build_notifications')
    @patch.object(ConcreteTestHandler, 'post_process')
    def test_handle_with_notifications(self, mock_post_process, mock_build_notifications):
        # Arrange: build_notifications returns a list with one notification
        mock_notification = Mock()
        mock_build_notifications.return_value = [mock_notification]

        result = self.handler.handle(self.mock_data)
        mock_build_notifications.assert_called_once_with(self.mock_data)
        mock_post_process.assert_called_once_with(self.mock_data)
        self.assertEqual(result, [mock_notification])

    @patch.object(ConcreteTestHandler, 'build_notifications')
    @patch.object(ConcreteTestHandler, 'post_process')
    def test_handle_without_notifications(self, mock_post_process, mock_build_notifications):
        mock_build_notifications.return_value = []
        result = self.handler.handle(self.mock_data)
        mock_build_notifications.assert_called_once_with(self.mock_data)
        mock_post_process.assert_not_called()
        self.assertEqual(result, [])
