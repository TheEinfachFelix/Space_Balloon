from __future__ import annotations

from fastapi import APIRouter

baseRouter = APIRouter(
    prefix='/api/v1',
)

nodeRouter = APIRouter(
    prefix='/api/v1/{node_name}',
)
