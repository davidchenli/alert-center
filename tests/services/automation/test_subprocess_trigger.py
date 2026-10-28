import subprocess
import unittest
from unittest.mock import Mock, patch

from audit_monitor_alert.domain.enums import AutomationAction
from audit_monitor_alert.services.automation.subprocess_trigger import SubprocessAutomationTrigger


class TestSubprocessAutomationTrigger(unittest.TestCase):

    def setUp(self):
        self.settings = Mock()
        self.adapter = SubprocessAutomationTrigger(self.settings)
        self.gke_params = {
            "container_name": "test-container",
            "namespace_name": "test-namespace",
            "cluster_name": "test-cluster",
            "zone": "test-zone",
            "project_id": "test-project"
        }

    def test_trigger_action_unknown_action(self):
        result = self.adapter.trigger_action("unknown_action", {})
        self.assertFalse(result)

    @patch('subprocess.run')
    def test_gke_restart_success(self, mock_subprocess_run):
        result = self.adapter.trigger_action(AutomationAction.GKE_RESTART, self.gke_params)

        self.assertTrue(result)
        self.assertEqual(mock_subprocess_run.call_count, 2)

    def test_gke_restart_missing_params(self):
        result = self.adapter.trigger_action(AutomationAction.GKE_RESTART, {"container_name": "test"})
        self.assertFalse(result)

    @patch('subprocess.run', side_effect=subprocess.CalledProcessError(1, 'cmd', 'stdout', 'stderr'))
    def test_gke_restart_called_process_error(self, mock_subprocess_run):
        result = self.adapter.trigger_action(AutomationAction.GKE_RESTART, self.gke_params)
        self.assertFalse(result)

    @patch('subprocess.run', side_effect=Exception("Unexpected error"))
    def test_gke_restart_generic_exception(self, mock_subprocess_run):
        result = self.adapter.trigger_action(AutomationAction.GKE_RESTART, self.gke_params)
        self.assertFalse(result)


