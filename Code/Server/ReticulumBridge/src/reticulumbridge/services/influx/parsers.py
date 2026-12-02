from __future__ import annotations

import ast
import json
import re
from datetime import datetime
from typing import Any

from influxdb_client.client.flux_table import FluxRecord
from influxdb_client.client.flux_table import FluxTable
from loguru import logger
from reticulumbridge.models import CommandData
from reticulumbridge.models import CommandType
from reticulumbridge.models import ResponseData
from reticulumbridge.models.dtos import CommandLogDTO

Scalar = str | int | float | bool


def parse_command_type(raw_cmd: Any) -> CommandType:
    if isinstance(raw_cmd, CommandType):
        return raw_cmd
    if isinstance(raw_cmd, str):
        cleaned = raw_cmd.removeprefix('CommandType.')
        try:
            return CommandType(cleaned)
        except ValueError:
            if cleaned in CommandType.__members__:
                return CommandType[cleaned]
    return CommandType.ping


def parse_dict_field(raw_value: Any) -> dict[str, Scalar]:
    if isinstance(raw_value, dict):
        return raw_value
    if isinstance(raw_value, str) and raw_value:
        for loader in (json.loads, ast.literal_eval):
            try:
                loaded = loader(raw_value)
                if isinstance(loaded, dict):
                    return loaded
            except (ValueError, SyntaxError):
                continue
        return {'raw': raw_value}
    return {}


def _format_timestamp(record: FluxRecord) -> str:
    rec_time = record.get_time()
    if isinstance(rec_time, datetime):
        return rec_time.isoformat()
    return str(rec_time or '')


def _parse_command_record(record: FluxRecord) -> tuple[str, int, CommandData] | None:
    values = record.values
    raw_cmd_id = values.get('command_id')
    if raw_cmd_id is None:
        return None

    try:
        command_id = int(raw_cmd_id)
    except (TypeError, ValueError):
        logger.warning(f"Ungültige command_id in InfluxDB: {raw_cmd_id}")
        return None

    node_name = str(values.get('node_name') or '')
    timestamp = _format_timestamp(record)
    data = CommandData(
        timestamp=timestamp,
        id=command_id,
        node_name=node_name,
        command=parse_command_type(values.get('command')),
        parameters=parse_dict_field(values.get('parameters')),
    )
    return node_name, command_id, data


def _parse_response_record(record: FluxRecord) -> tuple[str, int, ResponseData] | None:
    values = record.values
    raw_cmd_id = values.get('command_id')
    if raw_cmd_id is None:
        return None

    try:
        command_id = int(raw_cmd_id)
    except (TypeError, ValueError):
        logger.warning(f"Ungültige command_id in InfluxDB: {raw_cmd_id}")
        return None

    node_name = str(values.get('node_name') or '')
    timestamp = _format_timestamp(record)
    data = ResponseData(
        timestamp=timestamp,
        id=command_id,
        node_name=node_name,
        success=bool(values.get('success', True)),
        message=str(values.get('message') or ''),
        result=parse_dict_field(values.get('result')),
    )
    return node_name, command_id, data


def join_command_exchanges(
    command_tables: list[FluxTable],
    response_tables: list[FluxTable],
) -> list[CommandLogDTO]:
    exchanges: dict[tuple[str, int], CommandLogDTO] = {}

    for table in command_tables:
        for record in table.records:
            parsed = _parse_command_record(record)
            if parsed is None:
                continue
            node_name, command_id, cmd_data = parsed
            exchange = exchanges.setdefault(
                (node_name, command_id),
                CommandLogDTO(command_id=command_id, node_name=node_name),
            )
            exchange.command = cmd_data

    for table in response_tables:
        for record in table.records:
            parsed = _parse_response_record(record)
            if parsed is None:
                continue
            node_name, command_id, resp_data = parsed
            exchange = exchanges.setdefault(
                (node_name, command_id),
                CommandLogDTO(command_id=command_id, node_name=node_name),
            )
            exchange.response = resp_data

    return sorted(
        exchanges.values(),
        key=lambda item: (
            item.command.timestamp
            if item.command is not None
            else (item.response.timestamp if item.response is not None else ''),
            item.command_id,
        ),
    )


_DURATION_RE = re.compile(r'^-?\d+(ns|us|µs|ms|s|m|h|d|w)$')


def format_flux_bound(bound: str) -> str:
    value = bound.strip()
    if value in {'now()', '0'}:
        return value
    if _DURATION_RE.match(value):
        return value
    try:
        parsed_dt = datetime.fromisoformat(value)
        return json.dumps(parsed_dt.isoformat())
    except ValueError as exc:
        raise ValueError(f"Ungültiger InfluxDB-Zeitbereichswert: {bound!r}") from exc
