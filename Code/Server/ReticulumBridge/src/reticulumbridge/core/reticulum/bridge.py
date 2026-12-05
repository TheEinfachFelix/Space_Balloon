from __future__ import annotations

import RNS
from loguru import logger
from reticulumbridge.core.message_router import msg_destination
from reticulumbridge.core.reticulum.bridge_logger import _LOGURU_TO_RETICULUM_LEVEL
from reticulumbridge.core.reticulum.bridge_logger import _reticulum_log
from reticulumbridge.models import CommandData


class ReticulumBridge:
    def __init__(self):
        logger.info('ReticulumBridge wird initialisiert...')
        from reticulumbridge.dependencies import get_settings
        settings = get_settings()

        self.reticulum = RNS.Reticulum(
            configdir=settings.reticulum_bridge.reticulum.config_path,
            logdest=_reticulum_log,
            loglevel=_LOGURU_TO_RETICULUM_LEVEL[
                settings.reticulum_bridge.logging_level
            ],
        )

        # Initialize ReticulumBridge components here
        logger.success('ReticulumBridge erfolgreich initialisiert.')

    def __del__(self):
        logger.info('ReticulumBridge wird beendet...')
        # Clean up resources
        logger.success('ReticulumBridge erfolgreich beendet.')

    @msg_destination('send')
    def sendMsg(self, data: CommandData) -> None:
        # Daten Komprimieren und senden
        pass

    # Empfangene Daten werden dekomprimiert und an den Router geleitet
