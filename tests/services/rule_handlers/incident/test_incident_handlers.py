import unittest
from datetime import datetime
from unittest.mock import Mock

import pandas as pd

from domain import (
    AutomationAction,
    IncidentState,
    LogLevel,
    NotificationPriority,
    Platform,
    RuleName,
    Environment # Added
)
from domain import IncidentData
from services.rule_handlers.incident.base import (
    ConfigurableIncidentHandler,
)
from services.rule_handlers.incident.debezium_server import GkeContainerRestartHandler, \
    GkeLostConnectionHandler
from services.rule_handlers.incident import DefaultIncidentHandler
from services.rule_handlers.incident.generic import (
    PubsubDelayHandler,
    AiTagJobErrorHandler
)

from services.rule_handlers.incident.wagers_amount import WagersAmountErrorHandler
from common import setup_logging # Added
from domain import KEY_URL # Added


class TestConfigurableIncidentHandlerLogic(unittest.TestCase):

    def setUp(self):
        self.mock_settings = Mock()
        self.mock_settings.env = Environment.TEST
        self.mock_settings.log_level = LogLevel.DEBUG # Enable debug logging
        setup_logging(self.mock_settings.env, self.mock_settings.log_level)

        self.base_incident_data = IncidentData(
            raw_data={}, policy_name="test-policy", state="open",
            severity=LogLevel.CRITICAL, project="test-project", project_id="test-project-id",
            summary="A summary with threshold of 10 and label_key=label_value",
            resource={"labels": {"some_label": "resource_label_value"}},
            labels={"another_label": "incident_label_value", "label_key": "override_label"},
            start_timestamp=datetime.now(),
            end_timestamp=None, url="http://test.url", documentation={"content": "test doc"}, observed_value="5.0",
        )

    def test_can_handle(self):
        # Test with a single RuleName target
        handler = ConfigurableIncidentHandler()
        handler.target_rule_names = RuleName.GKE_CONTAINER_RESTART
        incident_data = self.base_incident_data
        incident_data.policy_name = RuleName.GKE_CONTAINER_RESTART.value
        self.assertTrue(handler.can_handle(incident_data))

        incident_data.policy_name = "some_other_rule"
        self.assertFalse(handler.can_handle(incident_data))

        # Test with a list of RuleName targets
        handler.target_rule_names = [RuleName.GKE_CONTAINER_RESTART, RuleName.GKE_LOST_CONNECTION]
        incident_data.policy_name = RuleName.GKE_LOST_CONNECTION.value
        self.assertTrue(handler.can_handle(incident_data))

    def test_get_title(self):
        handler = ConfigurableIncidentHandler()
        handler.raw_title_override = "Overridden Title"
        incident_data = self.base_incident_data
        incident_data.state = IncidentState.CLOSED.value
        title = handler.get_title(incident_data)
        self.assertEqual(title, "[RESOLVED] Overridden Title")

        handler.raw_title_override = None
        title = handler.get_title(incident_data)
        self.assertEqual(title, f"[RESOLVED] {self.base_incident_data.rule_name}")

    def test_build_notifications_with_extraction_and_fields(self):
        handler = ConfigurableIncidentHandler()
        handler.target_rule_names = RuleName.PUBSUB_DELAY # Dummy rule
        handler.summary_extract_patterns = {"Threshold": r"threshold of ([\d.]+)"}
        handler.label_extract_map = {"Custom Label": "label_key"}
        handler.extra_primary_fields = {"Threshold", "Custom Label"}
        
        incident_data = self.base_incident_data
        incident_data.policy_name = RuleName.PUBSUB_DELAY.value # For runbook matching

        notifications = handler.build_notifications(incident_data)
        self.assertEqual(len(notifications), 1)
        notification = notifications[0]
        
        primary_parts_dict = {item[0]: item[1] for item in notification.primary_parts if isinstance(item, tuple)}
        secondary_parts_dict = {item[0]: item[1] for item in notification.secondary_parts if isinstance(item, tuple)}
        
        # Check fields from _FIELD_DEFINITIONS that are primary
        self.assertIn(("Policy", RuleName.PUBSUB_DELAY.value), notification.primary_parts)
        self.assertIn(("Threshold", "10"), notification.primary_parts)
        self.assertIn(("Custom Label", "override_label"), notification.primary_parts)
        
        # Check fields from _FIELD_DEFINITIONS that are secondary
        self.assertIn("Summary", secondary_parts_dict)
        self.assertEqual(secondary_parts_dict["Summary"], "A summary with threshold of 10 and label_key=label_value")

        # Check links
        self.assertGreater(len(notification.links), 0)
        self.assertIn((KEY_URL, "http://test.url"), notification.links)


class IncidentHandlersTest(unittest.TestCase):

    def setUp(self):
        self.mock_bigquery_gateway = Mock()
        self.mock_automation_trigger = Mock()
        self.mock_settings = Mock()
        self.mock_settings.platform = "BBIN"
        self.mock_settings.project_id = "test-project"
        self.mock_settings.env = Environment.TEST
        self.mock_settings.log_level = LogLevel.DEBUG # Enable debug logging
        setup_logging(self.mock_settings.env, self.mock_settings.log_level)

        self.base_incident_data = IncidentData(
            raw_data={}, policy_name="Test Policy", state="open",
            severity=LogLevel.CRITICAL, project="test-project", project_id="test-project-id",
            summary="Test summary", resource={"labels": {}}, labels={}, start_timestamp=datetime.now(),
            end_timestamp=None, url=None, documentation=None, observed_value=None,
        )

    def test_default_incident_handler(self):
        handler = DefaultIncidentHandler()
        incident_data = self.base_incident_data
        incident_data.policy_name = "any_rule_name" # Set rule_name explicitly for BaseData property
        self.assertTrue(handler.can_handle(incident_data))

        incident_data.state = IncidentState.CLOSED.value
        incident_data.policy_name = "any_rule"
        notifications = handler.build_notifications(incident_data)
        self.assertEqual(notifications[0].priority, NotificationPriority.P4)
        self.assertIn("[RESOLVED]", notifications[0].title)
        

        self.assertIn(("Policy", "any_rule"), notifications[0].primary_parts) # Directly assert on the list
        # self.assertEqual(primary_parts_dict["Policy"], "any_rule") # policy_name is rule_name for IncidentData

    def test_wagers_amount_error_handler(self):
        handler = WagersAmountErrorHandler(self.mock_bigquery_gateway, self.mock_settings)
        incident_data = self.base_incident_data
        incident_data.policy_name = "資料品質異常通知-注單金額異常"
        incident_data.policy_name = incident_data.policy_name # Update rule_name from policy_name for can_handle
        incident_data.resource["labels"]["datascan_id"] = "some_table_name_123"

        mock_df = pd.DataFrame({
            'lobby_name': ['BB視訊'], 'game_code_name': ['game1'],
            'wagers_ids': ['1,2,3'], 'min_round_time': [datetime.now()],
            'max_round_time': [datetime.now()]
        })
        self.mock_bigquery_gateway.get_bet_abnormal.return_value = mock_df

        notifications = handler.build_notifications(incident_data)
    
        self.assertEqual(len(notifications), 1)
        self.assertEqual(notifications[0].priority, NotificationPriority.P1)
        

        self.assertIn(("Rule", RuleName.WAGERS_AMOUNT_ERROR), notifications[0].primary_parts)
        self.assertIn(("Project", self.mock_settings.project_id), notifications[0].primary_parts) # Check project too
        # Find the specific "詳細資訊" part that contains "BB視訊"
        found_detail = False
        for part in notifications[0].primary_parts:
            if isinstance(part, tuple) and part[0] == "詳細資訊" and "BB視訊" in part[1]:
                found_detail = True
                break
        self.assertTrue(found_detail, "Expected '詳細資訊' part containing 'BB視訊' not found")
        self.assertIn(WagersAmountErrorHandler.GT3_OPS_TAG, notifications[0].tags)
        self.mock_bigquery_gateway.get_bet_abnormal.assert_called_once_with(Platform.BBIN, 123)

    def test_wagers_amount_error_handler_no_lobby_id(self):
        handler = WagersAmountErrorHandler(self.mock_bigquery_gateway, self.mock_settings)
        incident_data = self.base_incident_data
        incident_data.policy_name = "資料品質異常通知-注單金額異常"
        incident_data.policy_name = incident_data.policy_name
        incident_data.resource["labels"]["datascan_id"] = "no_lobby_id_here"
        notifications = handler.build_notifications(incident_data)
        self.assertEqual(len(notifications), 0)

    def test_gke_lost_connection_handler_post_process(self):
        handler = GkeLostConnectionHandler(self.mock_automation_trigger)
        incident_data = self.base_incident_data
        incident_data.policy_name = RuleName.GKE_LOST_CONNECTION.value
        incident_data.policy_name = incident_data.policy_name
        incident_data.resource['labels'] = {
            "pod_name": "test-pod", "container_name": "test-container", "location": "us-central1-a"
        }

        # Test with OPEN state
        handler.post_process(incident_data)
        expected_params = incident_data.resource.get('labels', {}).copy()
        expected_params['zone'] = expected_params.get('location')
        self.mock_automation_trigger.trigger_action.assert_called_once_with(
            AutomationAction.GKE_RESTART, params=expected_params
        )

        # Test with CLOSED state
        self.mock_automation_trigger.reset_mock()
        incident_data.state = IncidentState.CLOSED.value
        handler.post_process(incident_data)
        self.mock_automation_trigger.trigger_action.assert_not_called()

    def test_gke_container_restart_handler(self):
        handler = GkeContainerRestartHandler()
        incident_data = self.base_incident_data
        incident_data.policy_name = RuleName.GKE_CONTAINER_RESTART.value
        incident_data.policy_name = incident_data.policy_name
        notifications = handler.build_notifications(incident_data)
        self.assertEqual(notifications[0].tags, [])

    def test_pubsub_delay_handler(self):
        handler = PubsubDelayHandler()
        incident_data = self.base_incident_data
        incident_data.policy_name = RuleName.PUBSUB_DELAY.value
        incident_data.policy_name = incident_data.policy_name
        incident_data.summary = "some summary with threshold of 123.45"
        incident_data.resource['labels']['subscription_id'] = 'test-sub'

        notifications = handler.build_notifications(incident_data)
        primary_parts = {part[0]: part[1] for part in notifications[0].primary_parts if isinstance(part, tuple)}

        self.assertEqual(primary_parts.get("Threshold"), "123.45")
        self.assertEqual(primary_parts.get("Subscription ID"), "test-sub")

    def test_ai_tag_job_error_handler(self):
        handler = AiTagJobErrorHandler()
        incident_data = self.base_incident_data
        incident_data.policy_name = RuleName.AI_TAG_JOB_ERROR.value
        incident_data.policy_name = incident_data.policy_name
        incident_data.summary = "stage=processing,task=vectorize"

        notifications = handler.build_notifications(incident_data)
        primary_parts = {part[0]: part[1] for part in notifications[0].primary_parts if isinstance(part, tuple)}

        self.assertIn("錯誤 Stage", primary_parts)
        self.assertEqual(primary_parts.get("錯誤 Stage"), "processing")
        self.assertIn("錯誤 Task", primary_parts)
        self.assertEqual(primary_parts.get("錯誤 Task"), "vectorize")
