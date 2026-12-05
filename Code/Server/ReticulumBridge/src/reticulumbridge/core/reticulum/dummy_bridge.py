from __future__ import annotations

from loguru import logger
from reticulumbridge.core.message_router import msg_destination
from reticulumbridge.core.reticulum import reticulum_send
from reticulumbridge.models import CommandData
from reticulumbridge.models import ResponseData


class DummyReticulumBridge:
    def __init__(self) -> None:
        logger.info('DummyReticulumBridge initialized')

    @msg_destination(reticulum_send)
    def sendMsg(self, data: CommandData) -> None:

        response = ResponseData(
            id=data.id,
            timestamp=data.timestamp,
            node_name=data.node_name,
            success=True,
            message=f'Dummy response for command {data.command}',
            result=data.parameters.copy(),
        )

        from reticulumbridge.dependencies import get_msg_router

        get_msg_router().route_message('response', response)
