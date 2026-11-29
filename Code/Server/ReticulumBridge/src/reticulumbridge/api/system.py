from __future__ import annotations

from reticulumbridge.api.api_utils import NodeName
from reticulumbridge.api.api_utils import send_command
from reticulumbridge.api.routes import nodeRouter
from reticulumbridge.models import CommandType
from reticulumbridge.models.dtos import SystemSignalStrengthDTO
from reticulumbridge.models.dtos import SystemStatusDTO
from reticulumbridge.models.dtos import to_dto


@nodeRouter.get(
    '/system/status',
    tags=['system'],
    response_model=SystemStatusDTO,
)
async def system_status(node_name: NodeName) -> SystemStatusDTO:
    result = await send_command(
        node_name=node_name,
        command=CommandType.get_status,
    )
    return to_dto(result, SystemStatusDTO)


@nodeRouter.get(
    '/system/signal-strength',
    tags=['system'],
    response_model=SystemSignalStrengthDTO,
)
async def system_signal_strength(
    node_name: NodeName,
) -> SystemSignalStrengthDTO:
    result = await send_command(
        node_name=node_name,
        command=CommandType.get_signal_strength,
    )
    return to_dto(result, SystemSignalStrengthDTO)


@nodeRouter.post('/system/peripheral/{name}/state', tags=['system'])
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
