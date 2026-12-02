from __future__ import annotations

from reticulumbridge.api.routes import baseRouter
from reticulumbridge.dependencies import get_influx_connector
from reticulumbridge.models.dtos import CommandLogDTO

from .api_utils import NodeName


@baseRouter.get('/command-logs', tags=['logs'])
def get_command_logs(node_name: NodeName | None = None) -> list[CommandLogDTO]:
    influx = get_influx_connector()
    return influx.get_command_exchanges(start='-54d', node_name=node_name)
