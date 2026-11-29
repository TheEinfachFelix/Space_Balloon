from __future__ import annotations

import datetime

from reticulumbridge.dependencies import get_command_handler
from reticulumbridge.models import CommandData
from reticulumbridge.models import CommandType


async def send_command(
        node_name: str,
        command: CommandType,
        parameters: dict = {},
):
    command_data = CommandData(
        timestamp=datetime.datetime.now().isoformat(),
        id=1,
        node_name=node_name,
        command=command,
        parameters=parameters,
    )
    handler = get_command_handler()
    return await handler.send_command(command_data)
