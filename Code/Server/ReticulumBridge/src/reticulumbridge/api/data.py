from __future__ import annotations

import datetime

from reticulumbridge.api.routes import nodeRouter
from reticulumbridge.dependencies import get_command_handler
from reticulumbridge.models import CommandData
from reticulumbridge.models import CommandType


@nodeRouter.post('/data/dump', tags=['data'])
async def data_dump():
    command = CommandData(
        timestamp=datetime.datetime.now().isoformat(),
        id=1,
        node_name='default',
        command=CommandType.reboot,
        parameters={},
    )
    handler = get_command_handler()
    return await handler.send_command(command)
