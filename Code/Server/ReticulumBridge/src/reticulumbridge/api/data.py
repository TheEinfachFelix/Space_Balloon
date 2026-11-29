from __future__ import annotations

from reticulumbridge.api.api_utils import NodeName
from reticulumbridge.api.api_utils import send_command
from reticulumbridge.api.routes import nodeRouter
from reticulumbridge.models import CommandType
from reticulumbridge.models.dtos import TelemetryDTO
from reticulumbridge.models.dtos import to_dto


@nodeRouter.post('/data/dump', tags=['data'])
async def data_dump(node_name: NodeName) -> None:
    await send_command(
        node_name=node_name,
        command=CommandType.dump_all_data,
    )


@nodeRouter.post('/data/telemetry/interval', tags=['data'])
async def data_telemetry_interval(
    node_name: NodeName,
    interval_seconds: int,
) -> None:
    await send_command(
        node_name=node_name,
        command=CommandType.set_telemetry_interval,
        parameters={'interval_s': interval_seconds},
    )


@nodeRouter.get(
    '/data/telemetry',
    tags=['data'],
    response_model=TelemetryDTO,
)
async def data_telemetry(node_name: NodeName) -> TelemetryDTO:
    result = await send_command(
        node_name=node_name,
        command=CommandType.dump_data,
    )
    return to_dto(result, TelemetryDTO)
