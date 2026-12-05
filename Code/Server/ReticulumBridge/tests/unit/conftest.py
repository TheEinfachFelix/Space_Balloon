from __future__ import annotations

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from reticulumbridge.config import APIConfig
from reticulumbridge.config import InfluxDBConfig
from reticulumbridge.config import InfluxDBSharedConfig
from reticulumbridge.config import ReticulumBridgeConfig
from reticulumbridge.config import ReticulumConfig
from reticulumbridge.config import Settings
from reticulumbridge.core.message_router import MsgRouter
from reticulumbridge.core.reticulum import reticulum_send
from reticulumbridge.services.influx.influx import InfluxConnector


@pytest.fixture
def mock_settings():
    """Vollständig ausgestattete
    Mock-Settings für alle Konfigurationsmodelle."""
    with patch('reticulumbridge.dependencies.get_settings') as mock_get:
        settings = MagicMock(spec=Settings)

        # InfluxDB Shared Config mocken
        settings.influxdb_shared_config = InfluxDBSharedConfig(
            url='http://localhost:8086',
            org='test-org',
            bucket='test-bucket',
        )

        # Reticulum Bridge Config mocken
        settings.reticulum_bridge = ReticulumBridgeConfig(
            logging_level='INFO',
            influxdb=InfluxDBConfig(
                token='test-token-123',
                telemetry_measurement='test-measurement',
                command_measurement='test-command-measurement',
                command_id_measurement='test-command-id-measurement',
            ),
            api=APIConfig(
                host='127.0.0.1',
                port=8000,
            ),
            reticulum=ReticulumConfig(
                timeout_s=0.2,  # Standard-Test-Timeout
                config_path='test-config.yaml',
            ),
            use_dummy_bridge=False,
            BalloonNodeNames=['node1', 'node2', 'node3'],
        )

        mock_get.return_value = settings
        yield settings


@pytest.fixture
def mock_reticulum_bridge():
    """Zentrale Fixture zum Mocken der Reticulum Bridge."""
    with (
        patch('reticulumbridge.dependencies.get_reticulum_bridge')
        as mock_get,
        patch('reticulumbridge.dependencies.get_msg_router')
        as mock_get_router,
    ):
        router = MsgRouter()
        mock_get_router.return_value = router

        bridge = MagicMock()
        bridge.sendMsg = MagicMock()
        mock_get.return_value = bridge
        router.register(reticulum_send, bridge.sendMsg)
        yield bridge


@pytest.fixture
def mock_influx_connector():
    """Mockt den Connector für Tests, die nur IDs erzeugen müssen."""
    with patch(
        'reticulumbridge.dependencies.get_influx_connector',
    ) as mock_get:
        connector = MagicMock()
        mock_get.return_value = connector
        yield connector


@pytest.fixture
def mock_influx_client():
    """Mockt den InfluxDBClient und dessen Write-API."""
    with patch('reticulumbridge.services.influx.influx.InfluxDBClient') as mock_cls:
        mock_client = MagicMock()
        mock_write_api = MagicMock()
        mock_client.write_api.return_value = mock_write_api
        mock_cls.return_value = mock_client
        yield mock_client, mock_write_api, mock_cls


@pytest.fixture
def influx_connector(mock_settings, mock_influx_client):
    """Erstellt eine InfluxConnector-Instanz mit gemocktem Client."""
    return InfluxConnector()
