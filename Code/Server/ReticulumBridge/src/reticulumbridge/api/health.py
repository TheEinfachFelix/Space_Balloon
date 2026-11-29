from __future__ import annotations

from reticulumbridge.api.routes import baseRouter


@baseRouter.get('/health', tags=['health'])
def health_check():
    return {'status': 'healthy', 'service': 'reticulum-bridge'}
