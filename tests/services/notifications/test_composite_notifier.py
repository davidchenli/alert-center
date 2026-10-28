import unittest
from unittest.mock import Mock, PropertyMock

from domain import NotificationTarget
from domain import Notification
from repositories.notifications import CompositeNotifier


class TestCompositeNotifier(unittest.TestCase):

    def setUp(self):
        # Mock individual notifiers
        self.mock_telegram_notifier = Mock()
        type(self.mock_telegram_notifier).target_type = PropertyMock(return_value=NotificationTarget.TELEGRAM)

        self.mock_jsm_notifier = Mock()
        type(self.mock_jsm_notifier).target_type = PropertyMock(return_value=NotificationTarget.JSM)

        self.notifiers = [self.mock_telegram_notifier, self.mock_jsm_notifier]
        self.composite_notifier = CompositeNotifier(self.notifiers)

    def test_send_to_all_targets(self):
        notification = Notification(
            title="Test",
            targets=[NotificationTarget.TELEGRAM, NotificationTarget.JSM]
        )
        self.mock_telegram_notifier.send.return_value = True
        self.mock_jsm_notifier.send.return_value = True

        result = self.composite_notifier.send(notification)

        self.mock_telegram_notifier.send.assert_called_once_with(notification)
        self.mock_jsm_notifier.send.assert_called_once_with(notification)
        self.assertTrue(result)

    def test_send_to_subset_of_targets(self):
        notification = Notification(
            title="Test",
            targets=[NotificationTarget.TELEGRAM]
        )
        self.mock_telegram_notifier.send.return_value = True

        result = self.composite_notifier.send(notification)

        self.mock_telegram_notifier.send.assert_called_once_with(notification)
        self.mock_jsm_notifier.send.assert_not_called()
        self.assertTrue(result)

    def test_one_notifier_fails(self):
        notification = Notification(
            title="Test",
            targets=[NotificationTarget.TELEGRAM, NotificationTarget.JSM]
        )
        self.mock_telegram_notifier.send.return_value = True
        self.mock_jsm_notifier.send.return_value = False  # This one fails

        result = self.composite_notifier.send(notification)

        self.mock_telegram_notifier.send.assert_called_once_with(notification)
        self.mock_jsm_notifier.send.assert_called_once_with(notification)
        self.assertFalse(result)

    def test_one_notifier_raises_exception(self):
        notification = Notification(
            title="Test",
            targets=[NotificationTarget.TELEGRAM, NotificationTarget.JSM]
        )
        self.mock_telegram_notifier.send.return_value = True
        self.mock_jsm_notifier.send.side_effect = Exception("JSM failed")

        result = self.composite_notifier.send(notification)

        self.mock_telegram_notifier.send.assert_called_once_with(notification)
        self.mock_jsm_notifier.send.assert_called_once_with(notification)
        self.assertFalse(result)

    def test_no_configured_notifier_for_target(self):
        notification = Notification(
            title="Test",
            targets=[NotificationTarget.GOOGLE_CHAT]  # This notifier is not configured
        )

        result = self.composite_notifier.send(notification)

        self.mock_telegram_notifier.send.assert_not_called()
        self.mock_jsm_notifier.send.assert_not_called()
        self.assertTrue(result)  # Should be true as no failures occurred


