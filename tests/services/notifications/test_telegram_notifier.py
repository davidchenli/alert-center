import unittest
from unittest.mock import Mock, patch

import requests

from domain import NotificationPriority
from domain import Notification
from repositories.notifications import TelegramNotifier


class TestTelegramNotifier(unittest.TestCase):

    def setUp(self):
        self.adapter = TelegramNotifier(bot_token="fake_token", chat_id="fake_chat")

    def test_format_message_full(self):
        notification = Notification(
            title="Test Full Notification",
            targets=[],
            priority=NotificationPriority.P2,
            primary_parts=[("Primary Key", "Value")],
            secondary_parts=[("Secondary Key", "Another Value")],
            links=[("Google", "http://google.com")],
            tags=["test-tag", "another-tag"],
        )

        formatted = self.adapter._format_message(notification)
        separator = "\n--------------------------------------------------\n"
        parts = formatted.split(separator)

        self.assertEqual(len(parts), 4)
        self.assertEqual("🟠 <b>Test Full Notification</b>", parts[0])
        self.assertEqual("<b>Primary Key</b>: 【Value】", parts[1])
        self.assertEqual('<b>Links:</b> <a href="http://google.com">Google</a>', parts[2])
        self.assertEqual("#test_tag #another_tag", parts[3])

    def test_format_message_minimal(self):
        notification = Notification(title="Test Minimal", targets=[], priority=NotificationPriority.P4)
        formatted = self.adapter._format_message(notification)

        self.assertEqual("🟢 <b>Test Minimal</b>", formatted)
        self.assertNotIn("----------------------------", formatted)

    def test_format_message_no_secondary_parts(self):
        notification = Notification(
            title="Test No Secondary",
            targets=[],
            priority=NotificationPriority.P1,
            primary_parts=[("Key", "Value")],
            links=[("Link", "http://a.com")],
            tags=["a-tag"],
        )
        formatted = self.adapter._format_message(notification)
        separator = "\n--------------------------------------------------\n"
        parts = formatted.split(separator)

        self.assertEqual(len(parts), 4)
        self.assertEqual("🔴 <b>Test No Secondary</b>", parts[0])
        self.assertEqual("<b>Key</b>: 【Value】", parts[1])
        self.assertIn("http://a.com", parts[2])
        self.assertEqual("#a_tag", parts[3])

    @patch('time.sleep')
    @patch('requests.post')
    def test_send_success(self, mock_post, mock_sleep):
        mock_post.return_value.status_code = 200
        notification = Notification(title="Test", targets=[])
        result = self.adapter.send(notification)
        self.assertTrue(result)
        mock_post.assert_called_once()
        mock_sleep.assert_not_called()

    @patch('time.sleep')
    @patch('requests.post')
    def test_send_retry_and_succeed(self, mock_post, mock_sleep):
        mock_post.side_effect = [
            Mock(status_code=429),
            Mock(status_code=200)
        ]
        notification = Notification(title="Test", targets=[])
        result = self.adapter.send(notification)
        self.assertTrue(result)
        self.assertEqual(mock_post.call_count, 2)
        mock_sleep.assert_called_once()

    @patch('time.sleep')
    @patch('requests.post')
    def test_send_all_retries_fail(self, mock_post, mock_sleep):
        mock_post.return_value.status_code = 500
        notification = Notification(title="Test", targets=[])
        result = self.adapter.send(notification)
        self.assertFalse(result)
        self.assertEqual(mock_post.call_count, self.adapter._max_retries)

    @patch('time.sleep')
    @patch('requests.post')
    def test_send_client_error_no_retry(self, mock_post, mock_sleep):
        mock_post.return_value.status_code = 400
        notification = Notification(title="Test", targets=[])
        result = self.adapter.send(notification)
        self.assertFalse(result)
        mock_post.assert_called_once()
        mock_sleep.assert_not_called()

    @patch('time.sleep')
    @patch('requests.post', side_effect=requests.exceptions.RequestException)
    def test_send_network_error_retry(self, mock_post, mock_sleep):
        notification = Notification(title="Test", targets=[])
        result = self.adapter.send(notification)
        self.assertFalse(result)
        self.assertEqual(mock_post.call_count, self.adapter._max_retries)

    def test_format_message_with_kv_and_simple_tags(self):
        notification = Notification(
            title="Test KV Tags",
            targets=[],
            priority=NotificationPriority.P3,
            tags=["simple-tag", "key:value", "another-key:some.value@123", "tag-with_underscore"],
        )

        formatted = self.adapter._format_message(notification)

        separator = "\n--------------------------------------------------\n"
        parts = formatted.split(separator)

        self.assertEqual(len(parts), 2)
        self.assertEqual("🟡 <b>Test KV Tags</b>", parts[0])

        expected_tag_block = (
            "#simple_tag "
            "key:#value "
            "another-key:#some.value@123 "
            "#tag_with_underscore"
        )
        self.assertEqual(expected_tag_block, parts[1])
