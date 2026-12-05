from __future__ import annotations

from typing import Any
from typing import TypeVar

from .base import APIResultDTO
from .command_log import CommandLogDTO
from .debug_log import DebugLogDTO
from .system_signal_strength import SystemSignalStrengthDTO
from .system_status import SystemStatusDTO
from .telemetry import TelemetryDTO

DTO = TypeVar('DTO', bound=APIResultDTO)


def to_dto(result: dict[str, Any], dto_type: type[DTO]) -> DTO:
    return dto_type.model_validate(result)


__all__ = [
    'APIResultDTO',
    'DebugLogDTO',
    'SystemSignalStrengthDTO',
    'SystemStatusDTO',
    'TelemetryDTO',
    'to_dto',
    'CommandLogDTO',
]
