from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from google.cloud import bigquery

from common import BigQueryTablesSettings
from repositories.gateways.bigquery_analytics_gateway import BigQueryAnalyticsGateway
from domain import SnoozeSource


@pytest.fixture
def mock_bigquery_client():
    with patch('google.cloud.bigquery.Client') as mock_client_constructor:
        mock_client = MagicMock()
        mock_client_constructor.return_value = mock_client
        yield mock_client


@pytest.fixture
def gateway(mock_bigquery_client):
    config = BigQueryTablesSettings(
        snooze_status_table='my_dataset.my_snooze_table'
    )
    return BigQueryAnalyticsGateway(project_id='test-project', config=config)


def test_is_snoozed_returns_true_when_in_interval(gateway, mock_bigquery_client):
    # Arrange
    mock_result = MagicMock()
    mock_result.result.return_value = [bigquery.Row((1,), {"_": 0})]
    mock_bigquery_client.query.return_value = mock_result
    
    current_time = datetime.now(timezone.utc)

    # Act
    result = gateway.is_snoozed('some_key', current_time)

    # Assert
    assert result is True
    call_args, call_kwargs = mock_bigquery_client.query.call_args
    query = call_args[0]
    job_config = call_kwargs['job_config']
    
    assert "BETWEEN `start_time` AND `end_time`" in query
    params = {p.name: p.value for p in job_config.query_parameters}
    assert params['snooze_key'] == 'some_key'
    assert params['project_id'] == 'test-project'
    assert params['current_time'] == current_time


def test_is_snoozed_returns_false_when_outside_interval(gateway, mock_bigquery_client):
    # Arrange
    mock_result = MagicMock()
    mock_result.result.return_value = []
    mock_bigquery_client.query.return_value = mock_result

    current_time = datetime.now(timezone.utc)

    # Act
    result = gateway.is_snoozed('some_key', current_time)

    # Assert
    assert result is False


def test_snooze_inserts_correct_interval(gateway, mock_bigquery_client):
    # Arrange
    snooze_key = 'test_key'
    duration = timedelta(hours=2)
    current_time = datetime.now(timezone.utc)
    
    # Act
    result = gateway.snooze(snooze_key, current_time, duration, source=SnoozeSource.SYSTEM)

    # Assert
    assert result is True
    call_args, call_kwargs = mock_bigquery_client.query.call_args
    query = call_args[0]
    job_config = call_kwargs['job_config']

    assert query.strip().startswith("INSERT INTO")
    params = {p.name: p.value for p in job_config.query_parameters}
    
    assert params['snooze_key'] == snooze_key
    assert params['project_id'] == 'test-project'
    assert params['start_time'] == current_time
    assert params['end_time'] == current_time + duration
    assert params['source'] == SnoozeSource.SYSTEM.value
    
    # Check if the duration is correctly applied
    time_diff = params['end_time'] - params['start_time']
    assert abs(time_diff - duration) < timedelta(seconds=1)

