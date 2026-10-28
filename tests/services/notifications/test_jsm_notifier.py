import unittest
from unittest.mock import patch

from domain import NotificationPriority
from domain import Notification
from repositories.notifications.jsm_notifier import JsmNotifier


class TestJsmNotifier(unittest.TestCase):

    def setUp(self):
        self.adapter = JsmNotifier(api_key="fake_key")

    def test_send_skips_low_priority(self):
        notification = Notification(title="Info", targets=[], priority=NotificationPriority.P4)
        result = self.adapter.send(notification)
        self.assertTrue(result)

    @patch('requests.post')
    def test_send_success(self, mock_post):
        mock_post.return_value.status_code = 202
        notification = Notification(
            title="Critical Alert",
            targets=[],
            priority=NotificationPriority.P1,
            primary_parts=[("Key", "Value")],
            secondary_parts=[("Secondary Key", "Secondary Value"), "Just a string secondary part"], # Added
            links=[("Link", "http://a.com")],
            tags=["tag1"]
        )
        result = self.adapter.send(notification)
        self.assertTrue(result)

        # Verify payload
        sent_payload = mock_post.call_args[1]['json']
        self.assertEqual(sent_payload['message'], "Critical Alert")
        self.assertIn("Key: 【Value】", sent_payload['description'])
        self.assertEqual(sent_payload['priority'], "P1")
        self.assertEqual(sent_payload['details']['Link'], 'http://a.com')
        self.assertEqual(sent_payload['details']['secondary_key'], 'Secondary Value') # Assert secondary part
        self.assertEqual(sent_payload['details']['info_2'], 'Just a string secondary part') # Assert secondary part string
        self.assertEqual(sent_payload['tags'], ['tag1'])

    @patch('requests.post')
    def test_send_failure(self, mock_post):
        mock_post.return_value.status_code = 400
        mock_post.return_value.text = "Bad Request"
        notification = Notification(title="Test", targets=[], priority=NotificationPriority.P2)
        result = self.adapter.send(notification)
        self.assertFalse(result)

    @patch('requests.post', side_effect=Exception("Network Error"))
    def test_send_exception(self, mock_post):
        notification = Notification(title="Test", targets=[], priority=NotificationPriority.P3)
        result = self.adapter.send(notification)
        self.assertFalse(result)