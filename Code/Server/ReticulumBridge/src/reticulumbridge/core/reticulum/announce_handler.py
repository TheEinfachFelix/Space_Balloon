from __future__ import annotations

import threading

import RNS
from loguru import logger

from .node_registry import KnownNodesRegistry


class InAnnounceHandler:
    """RNS-Announce-Handler, der eingehende Announces in KnownNodesRegistry einträgt."""

    def __init__(self, registry: KnownNodesRegistry) -> None:
        self.aspect_filter = None
        self._registry = registry

    def received_announce(
        self,
        destination_hash: bytes,
        announced_identity: RNS.Identity,
        app_data: bytes | None,
    ) -> None:
        self._registry.register_announce(destination_hash, app_data)


class OutAnnounceScheduler:
    """Verwaltet regelmäßige Announces für Destinations mit einem gemeinsamen Intervall."""

    def __init__(self, interval_sec: float | None) -> None:
        self._interval_sec = interval_sec
        self._timers: list[threading.Timer] = []
        self._stopped = False

    def add(
        self,
        destination: RNS.Destination,
        app_data: bytes | None = None,
        announce_immediately: bool = False,
    ) -> None:
        """Sendet optional sofort ein Announce und plant die Wiederholung."""
        if self._stopped:
            return

        if announce_immediately:
            self._emit_announce(destination, app_data)

        if self._interval_sec is not None and self._interval_sec > 0:
            self._schedule_next(destination, app_data)

    def _emit_announce(
        self,
        destination: RNS.Destination,
        app_data: bytes | None,
    ) -> None:
        try:
            destination.announce(app_data=app_data)
        except Exception as exc:
            logger.error(
                'Fehler beim Announce ({}): {}',
                destination.hexhash,
                exc,
            )

    def _schedule_next(
        self,
        destination: RNS.Destination,
        app_data: bytes | None,
    ) -> None:
        if self._stopped or self._interval_sec is None:
            return

        def _run() -> None:
            if self._stopped:
                return
            self._emit_announce(destination, app_data)
            self._schedule_next(destination, app_data)

        timer = threading.Timer(self._interval_sec, _run)
        timer.daemon = True
        timer.start()
        self._timers.append(timer)

    def stop(self) -> None:
        self._stopped = True
        for timer in self._timers:
            timer.cancel()
        self._timers.clear()
