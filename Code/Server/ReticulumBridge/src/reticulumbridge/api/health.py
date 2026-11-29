from __future__ import annotations

import datetime

from reticulumbridge.api.routes import baseRouter
from reticulumbridge.dependencies import get_command_handler
from reticulumbridge.models import CommandData
from reticulumbridge.models import CommandType


@baseRouter.get('/health', tags=['Health Check'])
def health_check():
    return {'status': 'healthy', 'service': 'reticulum-bridge'}


@baseRouter.post('/command/reboot')
async def reboot():
    command = CommandData(
        timestamp=datetime.datetime.now().isoformat(),
        id=1,
        node_name='default',
        command=CommandType.reboot,
        parameters={},
    )
    handler = get_command_handler()
    return await handler.send_command(command)
