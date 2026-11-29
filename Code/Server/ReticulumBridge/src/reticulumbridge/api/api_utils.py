from __future__ import annotations

import datetime
from typing import Annotated
from typing import TypeAlias

from pydantic import AfterValidator
from pydantic import WithJsonSchema
from reticulumbridge.dependencies import get_command_handler
from reticulumbridge.dependencies import get_settings
from reticulumbridge.models import CommandData
from reticulumbridge.models import CommandType


node_names = get_settings().reticulum_bridge.BalloonNodeNames


def validate_node_name(value: str) -> str:
    if value not in node_names:
        raise ValueError(
            f"Unknown node name '{value}'. "
            f"Allowed values: {', '.join(node_names)}",
        )
    return value


NodeName: TypeAlias = Annotated[
    str,
    AfterValidator(validate_node_name),
    WithJsonSchema({
        'type': 'string',
        'enum': node_names,
    }),
]


async def send_command(
        node_name: NodeName,
        command: CommandType,
        parameters: dict = {},
) -> dict:
    command_data = CommandData(
        timestamp=datetime.datetime.now().isoformat(),
        id=1,
        node_name=node_name,
        command=command,
        parameters=parameters,
    )
    handler = get_command_handler()

    response = await handler.send_command(command_data)
    if response is None:
        raise RuntimeError(
            f"Failed to send command '{command}' to node '{node_name}'",
        )
    if not response.success:
        raise RuntimeError(
            f"Command '{command}' to node '{node_name}' "
            f"failed with message '{response.message}'",
        )
    return response.result
