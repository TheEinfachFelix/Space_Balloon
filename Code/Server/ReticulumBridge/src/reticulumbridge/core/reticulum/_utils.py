from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import RNS
from loguru import logger
from pydantic import BaseModel

IncomingHandler = Callable[[str, bytes, RNS.Packet, type[BaseModel]], None]


@dataclass(frozen=True)
class DestinationSpec:
    name: str
    app_name: str
    aspects: tuple[str, ...]
    msg_type: type[BaseModel]
    proof_strategy: int = RNS.Destination.PROVE_ALL
    announce_on_start: bool = True


def load_or_create_identity(identity_path: Path) -> RNS.Identity:
    """Lädt eine bestehende Identity oder erzeugt eine neue und speichert sie."""
    identity_path.parent.mkdir(parents=True, exist_ok=True)

    if identity_path.exists():
        identity = RNS.Identity.from_file(str(identity_path))
        if identity is not None:
            logger.info(f'Identity geladen: {identity.hexhash}')
            return identity
        logger.warning(f'Identity-Datei defekt, erstelle neue: {identity_path}')

    identity = RNS.Identity()
    identity.to_file(str(identity_path))
    logger.info(f'Neue Identity erstellt und gespeichert: {identity.hexhash}')
    return identity


def create_in_destination(
    identity: RNS.Identity,
    spec: DestinationSpec,
    on_incoming: IncomingHandler,
) -> RNS.Destination:
    destination = RNS.Destination(
        identity,
        RNS.Destination.IN,
        RNS.Destination.SINGLE,
        spec.app_name,
        *spec.aspects,
    )
    destination.set_proof_strategy(spec.proof_strategy)
    destination.set_packet_callback(
        lambda raw, packet, dest_name=spec.name, model=spec.msg_type: on_incoming(
            dest_name,
            raw,
            packet,
            model,
        ),
    )
    return destination
