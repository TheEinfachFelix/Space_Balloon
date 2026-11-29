from __future__ import annotations

from reticulumbridge.api.api_utils import NodeName
from reticulumbridge.api.api_utils import send_command
from reticulumbridge.api.routes import nodeRouter
from reticulumbridge.models import CommandType


@nodeRouter.get('/system/status', tags=['health'])
async def system_status(node_name: NodeName) -> dict:
    return await send_command(
        node_name=node_name,
        command=CommandType.get_status,
    )


@nodeRouter.get('/system/signal-strength', tags=['health'])
async def system_signal_strength(node_name: NodeName) -> dict:
    return await send_command(
        node_name=node_name,
        command=CommandType.get_signal_strength,
    )


@nodeRouter.post('/system/peripheral/{name}/state', tags=['health'])
async def system_peripheral_state(
    node_name: NodeName,
    name: str,
    state: bool,
) -> None:
    await send_command(
        node_name=node_name,
        command=CommandType.get_peripheral_state,
        parameters={'peripheral_name': name, 'state': state},
    )
