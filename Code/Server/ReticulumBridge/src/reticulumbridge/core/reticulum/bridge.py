from __future__ import annotations

from pathlib import Path

import RNS
from loguru import logger
from pydantic import BaseModel
from reticulumbridge.core.message_router import msg_destination
from reticulumbridge.core.reticulum import reticulum_response
from reticulumbridge.core.reticulum import reticulum_send
from reticulumbridge.core.reticulum import reticulum_telemetry
from reticulumbridge.core.reticulum._utils import create_in_destination
from reticulumbridge.core.reticulum._utils import DestinationSpec
from reticulumbridge.core.reticulum._utils import load_or_create_identity
from reticulumbridge.core.reticulum.announce_handler import InAnnounceHandler
from reticulumbridge.core.reticulum.announce_handler import OutAnnounceScheduler
from reticulumbridge.core.reticulum.bridge_logger import _LOGURU_TO_RETICULUM_LEVEL
from reticulumbridge.core.reticulum.bridge_logger import _reticulum_log
from reticulumbridge.core.reticulum.node_registry import KnownNodesRegistry
from reticulumbridge.core.reticulum.parser import compress
from reticulumbridge.core.reticulum.parser import decompress
from reticulumbridge.models import CommandData
from reticulumbridge.models import ResponseData
from reticulumbridge.models import TelemetryData


class ReticulumBridge:
    def __init__(self) -> None:
        logger.info('ReticulumBridge wird initialisiert...')
        from reticulumbridge.dependencies import get_settings

        settings = get_settings()
        rb_settings = settings.reticulum_bridge
        self.app_name = rb_settings.reticulum.app_name

        self.reticulum = RNS.Reticulum(
            configdir=rb_settings.reticulum.config_path,
            logdest=_reticulum_log,
            loglevel=_LOGURU_TO_RETICULUM_LEVEL[rb_settings.logging_level],
        )

        identity_path = Path(rb_settings.reticulum.identity_path)
        self.identity = load_or_create_identity(identity_path)

        self.known_nodes = KnownNodesRegistry()
        self._announce_handler = InAnnounceHandler(self.known_nodes)
        RNS.Transport.register_announce_handler(self._announce_handler)

        self._announce_scheduler = OutAnnounceScheduler(interval_sec=300.0)
        self.destinations: dict[str, RNS.Destination] = {}

        dests = [
            DestinationSpec(
                name=reticulum_response,
                app_name=self.app_name,
                aspects=(reticulum_response,),
                msg_type=ResponseData,
                proof_strategy=RNS.Destination.PROVE_ALL,
            ),
            DestinationSpec(
                name=reticulum_telemetry,
                app_name=self.app_name,
                aspects=(reticulum_telemetry,),
                msg_type=TelemetryData,
                proof_strategy=RNS.Destination.PROVE_NONE,
            ),
        ]

        self._init_destinations(dests)

        logger.success('ReticulumBridge erfolgreich initialisiert.')

    def _init_destinations(self, dests: list[DestinationSpec]) -> None:
        """Registriert alle eingehenden Destinations zentral und erweiterbar."""
        for spec in dests:
            dest = create_in_destination(
                self.identity,
                spec,
                on_incoming=self._handle_incoming_packet,
            )
            self.destinations[spec.name] = dest
            self._announce_scheduler.add(
                destination=dest,
                app_data=(spec.app_name + '.' + spec.name).encode('utf-8'),
                announce_immediately=spec.announce_on_start,
            )

    def _handle_incoming_packet(
        self,
        destination: str,
        raw: bytes,
        packet: RNS.Packet,
        msg_type: type[BaseModel],
    ) -> None:
        """Gemeinsame Pipeline: Dekomprimieren, parsen und an den Router geben."""
        from reticulumbridge.dependencies import get_msg_router
        try:
            decompressed = decompress(raw, msg_type)
            logger.debug(
                f'Paket empfangen auf Kanal "{destination}" '
                f'(Hash={packet.destination_hash.hex() if packet.destination_hash else "unknown"})',
            )
            # Hier deinen Router / Dispatcher aufrufen
            get_msg_router().route_message(dest_name=destination, data=decompressed)
        except Exception as exc:
            logger.error(
                f'Fehler beim Verarbeiten eines Pakets auf Kanal "{destination}": {exc}',
            )

    @msg_destination(reticulum_send)
    def sendMsg(self, data: CommandData) -> None:
        """Serialisiert, komprimiert und sendet CommandData an eine Ziel-Destination."""
        dest_bytes = self.known_nodes.get_dest_hash(data.node_name)
        if dest_bytes is None:
            logger.warning(
                f'Kein Announce für node_name="{data.node_name}" bekannt – Senden abgebrochen.',
            )
            return

        if not RNS.Transport.has_path(dest_bytes):
            logger.info(f'Kein Pfad zu {data.node_name} ({dest_bytes.hex()}) bekannt – fordere Path an.')
            RNS.Transport.request_path(dest_bytes)
            return

        identity = RNS.Identity.recall(dest_bytes)
        if identity is None:
            logger.warning(f'Keine Identity zu {dest_bytes.hex()} im Cache gefunden.')
            return

        logger.warning('send was called3')

        out_dest = RNS.Destination(
            identity,
            RNS.Destination.OUT,
            RNS.Destination.SINGLE,
            self.app_name,
            'command',
        )

        logger.warning('send was called')

        wire_payload = compress(data, CommandData)

        logger.warning('send was called4')

        packet = RNS.Packet(out_dest, wire_payload)
        logger.warning('send was called44')
        receipt = packet.send()
        logger.warning('send was called4444')
        if receipt is None:
            logger.error('Paket konnte nicht gesendet werden (Payload ggf. zu groß für Einzelpaket).')

    def __del__(self) -> None:
        logger.info('ReticulumBridge wird beendet...')
        self.destinations.clear()
        self._announce_scheduler.stop()
        logger.success('ReticulumBridge erfolgreich beendet.')
