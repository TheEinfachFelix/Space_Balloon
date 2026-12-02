from __future__ import annotations

from pydantic import BaseModel

from ..command import CommandData
from ..response import ResponseData


class CommandLogDTO(BaseModel):
    command_id: int
    node_name: str
    command: CommandData | None = None
    response: ResponseData | None = None
