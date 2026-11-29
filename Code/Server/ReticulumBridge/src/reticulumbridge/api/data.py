from __future__ import annotations

from reticulumbridge.api.api_utils import NodeName
from reticulumbridge.api.api_utils import send_command
from reticulumbridge.api.routes import nodeRouter
from reticulumbridge.models import CommandType


@nodeRouter.post('/data/dump', tags=['data'])
async def data_dump(node_name: NodeName) -> None:
    await send_command(
        node_name=node_name,
        command=CommandType.dump_all_data,
    )


@nodeRouter.post('/data/telemetry/interval', tags=['data'])
async def data_telemetry_interval(
    node_name: NodeName,
    interval_s: int,
) -> None:
    await send_command(
        node_name=node_name,
        command=CommandType.set_telemetry_interval,
        parameters={'interval_s': interval_s},
    )


@nodeRouter.get('/data/telemetry', tags=['data'])
async def data_telemetry(node_name: NodeName) -> dict:
    return await send_command(
        node_name=node_name,
        command=CommandType.dump_data,
    )
