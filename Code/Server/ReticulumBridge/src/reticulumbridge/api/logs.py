from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import Query
from pydantic import AfterValidator
from reticulumbridge.api.routes import baseRouter
from reticulumbridge.dependencies import get_influx_connector
from reticulumbridge.models.dtos import CommandLogDTO
from reticulumbridge.services.influx.parsers import _DURATION_RE

from .api_utils import NodeName


def validate_flux_bound(value: str) -> str:
    cleaned = value.strip()
    if cleaned in {'now()', '0'}:
        return cleaned
    if _DURATION_RE.match(cleaned):
        return cleaned
    try:
        datetime.fromisoformat(cleaned)
        return cleaned
    except ValueError as exc:
        raise ValueError(
            "Muss eine relative Flux-Duration (z. B. '-24h', '-54d'), "
            "'now()', '0' oder ein ISO-8601-/RFC3339-Zeitstempel sein.",
        ) from exc


FluxStartParam = Annotated[
    str,
    AfterValidator(validate_flux_bound),
    Query(
        description=(
            'Startzeitpunkt für die Abfrage in InfluxDB. Erlaubt sind relative '
            "Durations wie '-24h' oder '-54d', '0', 'now()' oder ein "
            "ISO-8601-/RFC3339-Zeitstempel (z. B. '2026-12-01T00:00:00Z')."
        ),
        examples=['-24h', '-54d', '2026-12-01T00:00:00Z'],
    ),
]

FluxStopParam = Annotated[
    str,
    AfterValidator(validate_flux_bound),
    Query(
        description=(
            "Endzeitpunkt für die Abfrage in InfluxDB. Standardmäßig 'now()'. "
            "Erlaubt sind 'now()', '0', relative Durations (z. B. '-1h') oder "
            'ein ISO-8601-/RFC3339-Zeitstempel.'
        ),
        examples=['now()', '-1h', '2026-12-02T20:00:00Z'],
    ),
]


@baseRouter.get('/command-logs', tags=['logs'])
def get_command_logs(
    node_name: NodeName | None = None,
    start: FluxStartParam = '-1d',
    stop: FluxStopParam = 'now()',
) -> list[CommandLogDTO]:
    influx = get_influx_connector()
    return influx.get_command_exchanges(start=start, stop=stop, node_name=node_name)
