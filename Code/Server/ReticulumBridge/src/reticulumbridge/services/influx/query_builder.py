from __future__ import annotations

import json


def build_last_command_id_query(bucket: str, measurement: str) -> str:
    return (
        f'from(bucket: {json.dumps(bucket)})'
        '\n  |> range(start: 0)'
        f'\n  |> filter(fn: (r) => r["_measurement"] == {json.dumps(measurement)})'
        '\n  |> filter(fn: (r) => r["_field"] == "id")'
        '\n  |> group(columns: [])'
        '\n  |> max(column: "_value")'
    )


def build_command_events_query(
    bucket: str,
    measurement: str,
    event_type: str,
    start: str = '-24h',
    stop: str = 'now()',
    node_name: str | None = None,
) -> str:
    node_filter = (
        f'\n  |> filter(fn: (r) => r["node_name"] == {json.dumps(node_name)})'
        if node_name
        else ''
    )
    return (
        f'from(bucket: {json.dumps(bucket)})'
        f'\n  |> range(start: {start}, stop: {stop})'
        f'\n  |> filter(fn: (r) => r["_measurement"] == {json.dumps(measurement)})'
        f'{node_filter}'
        f'\n  |> filter(fn: (r) => r["event_type"] == {json.dumps(event_type)} and exists r["command_id"])'
        '\n  |> pivot('
        'rowKey: ["_time", "node_name", "command_id"], '
        'columnKey: ["_field"], '
        'valueColumn: "_value"'
        ')'
    )
