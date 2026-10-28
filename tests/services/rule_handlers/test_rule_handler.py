import unittest
from unittest.mock import Mock, patch

from domain import BaseData
from services.rule_handlers.rule_handler import RuleHandler


# Create a concrete implementation of the abstract RuleHandler for testing
class ConcreteTestHandler(RuleHandler):
    def can_handle(self, data: BaseData) -> bool:
        # This method is not the focus of this test
        return True

    def build_notifications(self, data: BaseData) -> list:
        # This will be mocked
        pass

    def post_process(self, data: BaseData) -> None:
        # This will be checked for calls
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

        # Act: Call the handle method
        result = self.handler.handle(self.mock_data)

        # Assert: Check that build_notifications and post_process were called
        mock_build_notifications.assert_called_once_with(self.mock_data)
        mock_post_process.assert_called_once_with(self.mock_data)
        self.assertEqual(result, [mock_notification])

    @patch.object(ConcreteTestHandler, 'build_notifications')
    @patch.object(ConcreteTestHandler, 'post_process')
    def test_handle_without_notifications(self, mock_post_process, mock_build_notifications):
        # Arrange: build_notifications returns an empty list
        mock_build_notifications.return_value = []

        # Act: Call the handle method
        result = self.handler.handle(self.mock_data)

        # Assert: Check that build_notifications was called, but post_process was not
        mock_build_notifications.assert_called_once_with(self.mock_data)
        mock_post_process.assert_not_called()
        self.assertEqual(result, [])


