import unittest
from unittest.mock import Mock, patch

from domain import IncidentState, NotificationPriority
from domain import Notification
from repositories.notifications.google_chat_notifier import GoogleChatNotifier


class TestGoogleChatNotifier(unittest.TestCase):
    def setUp(self):
        # Mock settings object
        self.settings = Mock()
        self.settings.google_chat_webhook_url = "http://fake.webhook.url"
        self.settings.google_chat_icon_critical = "http://fake.icon/critical"
        self.settings.google_chat_icon_error = "http://fake.icon/error"
        self.settings.google_chat_icon_warning = "http://fake.icon/warning"
        self.settings.google_chat_icon_incident_open = "http://fake.icon/open"
        self.settings.google_chat_icon_incident_closed = "http://fake.icon/closed"

        self.adapter = GoogleChatNotifier(self.settings)

    def test_build_card_payload_full(self):
        notification = Notification(
            title="Test Title",
            targets=[],
            priority=NotificationPriority.P1,
            primary_parts=[
                ("State", IncidentState.OPEN.value),
                ("Documentation", "http://docs.url"), # Added for testing
                ("Key1", "Value1"),
                ("Message", "<pre>code</pre>")
            ],
            secondary_parts=[("Key2", "Value2")],
            links=[("URL", "http://link.url")],
            tags=["tag1", "tag2"]
        )
        payload = self.adapter._build_card_payload(notification)
        card = payload["cardsV2"][0]["card"]

        self.assertEqual(card["header"]["title"], "Test Title")
        self.assertEqual(card["header"]["subtitle"], "http://docs.url") # Assert subtitle
        self.assertEqual(card["header"]["imageUrl"], self.settings.google_chat_icon_incident_open)

        # Priority Section
        self.assertIn("Priority", card["sections"][0]["widgets"][0]["decoratedText"]["text"])
        self.assertIn("Critical", card["sections"][0]["widgets"][0]["decoratedText"]["text"])

        # Primary widgets
        self.assertEqual(len(card["sections"][1]["widgets"]), 2)  # State and Documentation consumed by header

    def test_build_card_payload_minimal(self):
        notification = Notification(title="Minimal Title", targets=[], priority=NotificationPriority.P4)
        payload = self.adapter._build_card_payload(notification)
        card = payload["cardsV2"][0]["card"]
        self.assertEqual(card["header"]["title"], "Minimal Title")
        # P4 has no icon, so only 1 widget for text
        self.assertEqual(len(card["sections"][0]["widgets"]), 1)
        self.assertNotIn("startIcon", card["sections"][0]["widgets"][0]["decoratedText"])

    def test_build_card_payload_variations(self):
        notification = Notification(
            title="Variations Test",
            targets=[],
            priority=NotificationPriority.P2,
            primary_parts=[
                ("State", IncidentState.CLOSED.value),
                ("KeyWithNone", None),  # This should be skipped
                "Just a string part"
            ],
            secondary_parts=[],  # No secondary parts
        )
        payload = self.adapter._build_card_payload(notification)
        card = payload["cardsV2"][0]["card"]

        # 1. Test "CLOSED" state icon
        self.assertEqual(card["header"]["imageUrl"], self.settings.google_chat_icon_incident_closed)

        # 2. Test that KeyWithNone was skipped and "Just a string part" was included
        primary_widgets = card["sections"][1]["widgets"]
        self.assertEqual(len(primary_widgets), 1)
        self.assertIn("Just a string part", primary_widgets[0]["textParagraph"]["text"])

        # 3. Test that no collapsible section for secondary parts was created
        self.assertEqual(len(card["sections"]), 2) # Priority and Primary

    @patch('requests.post')
    def test_send_success(self, mock_post):
        mock_post.return_value.status_code = 200
        notification = Notification(title="Test", targets=[])
        result = self.adapter.send(notification)
        self.assertTrue(result)
        mock_post.assert_called_once()

    @patch('requests.post')
    def test_send_failure(self, mock_post):
        mock_post.return_value.status_code = 400
        mock_post.return_value.text = "Bad Request"
        notification = Notification(title="Test", targets=[])
        result = self.adapter.send(notification)
        self.assertFalse(result)

    @patch('requests.post', side_effect=Exception("Network Error"))
    def test_send_exception(self, mock_post):
        notification = Notification(title="Test", targets=[])
        result = self.adapter.send(notification)
        self.assertFalse(result)


