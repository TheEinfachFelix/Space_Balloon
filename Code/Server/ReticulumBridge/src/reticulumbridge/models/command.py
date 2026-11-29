from __future__ import annotations

from enum import Enum

from pydantic import Field
from pydantic import field_serializer

from .base import BaseData


class CommandType(str, Enum):
    _value_: str

    ping = 'ping'
    get_status = 'get_status'
    set_mode = 'set_mode'

    reboot = 'reboot'
    dump_all_data = 'dump_all'
    dump_data = 'dump'
    set_telemetry_interval = 'set_telemetry_interval'
    reset_neighbour = 'reset_neighbour'
    debug_log = 'debug_log'
    get_signal_strength = 'get_sig_strength'
    get_peripheral_state = 'get_peripheral_state'


class CommandData(BaseData):
    command: CommandType = CommandType.ping
    parameters: dict[str, str | int | float | bool] = Field(
        default_factory=dict,
    )

    @field_serializer('command')
    def serialize_command(self, command: CommandType) -> str:
        return command.value
