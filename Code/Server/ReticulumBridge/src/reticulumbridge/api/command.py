from __future__ import annotations

from reticulumbridge.api.api_utils import NodeName
from reticulumbridge.api.api_utils import send_command
from reticulumbridge.api.routes import nodeRouter
from reticulumbridge.models import CommandType
from reticulumbridge.models.dtos import DebugLogDTO
from reticulumbridge.models.dtos import to_dto


@nodeRouter.post('/command/reboot', tags=['command'])
async def reboot(node_name: NodeName) -> None:
    await send_command(
        node_name=node_name,
        command=CommandType.reboot,
    )


@nodeRouter.post('/command/reset-neighbour', tags=['command'])
async def reset_neighbour(node_name: NodeName) -> None:
    await send_command(
        node_name=node_name,
        command=CommandType.reset_neighbour,
    )


@nodeRouter.post(
    '/command/debug-log',
    tags=['command'],
    response_model=DebugLogDTO,
)
async def debug_log(node_name: NodeName) -> DebugLogDTO:
    result = await send_command(
        node_name=node_name,
        command=CommandType.debug_log,
    )
    return to_dto(result, DebugLogDTO)
