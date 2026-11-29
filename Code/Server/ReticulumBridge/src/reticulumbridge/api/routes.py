from __future__ import annotations

from fastapi import APIRouter
from reticulumbridge.dependencies import get_settings

baseRouter = APIRouter(
    prefix='/api/v1',
)

nodeRouter = APIRouter(
    prefix='/api/v1/{node_name}',
)


@baseRouter.get('/nodes')
def list_nodes() -> list[str]:
    return get_settings().reticulum_bridge.BalloonNodeNames
