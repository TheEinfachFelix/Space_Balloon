from __future__ import annotations

import RNS
from loguru import logger

_RETICULUM_TO_LOGURU_LEVEL = {
    RNS.LOG_CRITICAL: 'CRITICAL',
    RNS.LOG_ERROR: 'ERROR',
    RNS.LOG_WARNING: 'WARNING',
    RNS.LOG_NOTICE: 'INFO',
    RNS.LOG_INFO: 'INFO',
    RNS.LOG_VERBOSE: 'DEBUG',
    RNS.LOG_DEBUG: 'DEBUG',
    RNS.LOG_PATHING: 'DEBUG',
    RNS.LOG_EXTREME: 'DEBUG',
}

_LOGURU_TO_RETICULUM_LEVEL = {
    'CRITICAL': RNS.LOG_CRITICAL,
    'ERROR': RNS.LOG_ERROR,
    'WARNING': RNS.LOG_WARNING,
    'INFO': RNS.LOG_INFO,
    'DEBUG': RNS.LOG_DEBUG,
}


def _reticulum_log(message: str) -> None:
    for reticulum_level, loguru_level in _RETICULUM_TO_LOGURU_LEVEL.items():
        label = RNS.loglevelname(reticulum_level)
        if label in message:
            log_message = message.split(label, 1)[1].strip()
            logger.log(loguru_level, log_message)
            return

    logger.warning('Unrecognized Reticulum log message format: {}', message)
