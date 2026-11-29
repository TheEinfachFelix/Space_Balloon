from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from reticulumbridge import create_app
from reticulumbridge.api import api_utils
from reticulumbridge.api import command as command_api
from reticulumbridge.api import data as data_api
from reticulumbridge.api import system as system_api
from reticulumbridge.models import CommandType
from reticulumbridge.models import ResponseData


NODE_NAME = api_utils.node_names[0]


@pytest.mark.parametrize(
    (
        'method',
        'path',
        'api_module',
        'command',
        'parameters',
        'result',
    ),
    [
        (
            'POST',
            '/data/dump',
            data_api,
            CommandType.dump_all_data,
            None,
            None,
        ),
        (
            'POST',
            '/data/telemetry/interval?interval_seconds=45',
            data_api,
            CommandType.set_telemetry_interval,
            {'interval_s': 45},
            None,
        ),
        (
            'GET',
            '/data/telemetry',
            data_api,
            CommandType.dump_data,
            None,
            {'temperature': 12.5},
        ),
        (
            'GET',
            '/system/status',
            system_api,
            CommandType.get_status,
            None,
            {'status': 'ready'},
        ),
        (
            'POST',
            '/command/reboot',
            command_api,
            CommandType.reboot,
            None,
            None,
        ),
        (
            'POST',
            '/command/reset-neighbour',
            command_api,
            CommandType.reset_neighbour,
            None,
            None,
        ),
        (
            'GET',
            '/command/debug-log',
            command_api,
            CommandType.debug_log,
            None,
            {'logs': ['started']},
        ),
        (
            'GET',
            '/system/signal-strength',
            system_api,
            CommandType.get_signal_strength,
            None,
            {'strength': -72},
        ),
        (
            'POST',
            '/system/peripheral/sensor/state?state=true',
            system_api,
            CommandType.get_peripheral_state,
            {'peripheral_name': 'sensor', 'state': True},
            None,
        ),
    ],
)
def test_api_endpoint_sends_expected_command_and_returns_result(
    monkeypatch,
    method,
    path,
    api_module,
    command,
    parameters,
    result,
):
    send_command = AsyncMock(return_value=result or {})
    monkeypatch.setattr(api_module, 'send_command', send_command)
    client = TestClient(create_app())

    response = client.request(
        method,
        f'/api/v1/{NODE_NAME}{path}',
    )

    assert response.status_code == 200
    if result is None:
        assert response.json() is None
    else:
        assert response.json() == result

    expected_call = {
        'node_name': NODE_NAME,
        'command': command,
    }
    if parameters is not None:
        expected_call['parameters'] = parameters
    send_command.assert_awaited_once_with(**expected_call)


def test_validate_node_name_accepts_configured_name():
    assert api_utils.validate_node_name(NODE_NAME) == NODE_NAME


def test_validate_node_name_rejects_unknown_name():
    with pytest.raises(ValueError, match='Unknown node name'):
        api_utils.validate_node_name('unknown-node')


@pytest.mark.asyncio
async def test_send_command_builds_command_and_returns_result(monkeypatch):
    result = {'status': 'ready'}
    handler = SimpleNamespace(
        send_command=AsyncMock(
            return_value=ResponseData(
                id=1,
                timestamp='2026-01-01T00:00:00',
                node_name=NODE_NAME,
                result=result,
            ),
        ),
    )
    monkeypatch.setattr(
        api_utils,
        'get_command_handler',
        lambda: handler,
    )

    response = await api_utils.send_command(
        node_name=NODE_NAME,
        command=CommandType.get_status,
        parameters={'include_details': True},
    )

    assert response == result
    sent_command = handler.send_command.await_args.args[0]
    assert sent_command.node_name == NODE_NAME
    assert sent_command.command is CommandType.get_status
    assert sent_command.parameters == {'include_details': True}
    datetime.fromisoformat(sent_command.timestamp)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ('response', 'message'),
    [
        (None, 'Failed to send command'),
        (
            ResponseData(
                id=1,
                timestamp='now',
                node_name=NODE_NAME,
                success=False,
                message='device unavailable',
            ),
            "failed with message 'device unavailable'",
        ),
    ],
)
async def test_send_command_raises_when_command_fails(
    monkeypatch,
    response,
    message,
):
    handler = SimpleNamespace(send_command=AsyncMock(return_value=response))
    monkeypatch.setattr(
        api_utils,
        'get_command_handler',
        lambda: handler,
    )

    with pytest.raises(RuntimeError, match=message):
        await api_utils.send_command(
            node_name=NODE_NAME,
            command=CommandType.get_status,
        )
