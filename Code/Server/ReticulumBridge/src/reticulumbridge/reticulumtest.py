from __future__ import annotations

import argparse
import json
import signal
import sys
import threading
import time
import zlib
from datetime import datetime
from datetime import timezone
from enum import Enum
from pathlib import Path
from typing import Any

import RNS
from loguru import logger
from pydantic import BaseModel
from pydantic import Field
from pydantic import field_serializer

try:
    from reticulumbridge.core.reticulum.parser import compress as _bridge_compress
    from reticulumbridge.core.reticulum.parser import decompress as _bridge_decompress

    _HAS_BRIDGE_PARSER = True
except ImportError:
    _HAS_BRIDGE_PARSER = False


# --- Datenmodelle (kompatibel zu base.py, command.py, response.py, telemetry.py) ---


class BaseData(BaseModel):
    timestamp: str
    id: int
    node_name: str


class CommandType(str, Enum):
    _value_: str

    ping = 'ping'
    get_status = 'get_status'
    set_mode = 'set_mode'

    reboot = 'reboot'
    dump_all_data = 'dump_all'
    dump_data = 'dump'
    set_telemetry_interval = 'set_telemetry_interval'
    reset_neighbour = 'reset_neighbour'
    debug_log = 'debug_log'
    get_signal_strength = 'get_sig_strength'
    get_peripheral_state = 'get_peripheral_state'


class CommandData(BaseData):
    command: CommandType = CommandType.ping
    parameters: dict[str, str | int | float | bool] = Field(
        default_factory=dict,
    )

    @field_serializer('command')
    def serialize_command(self, command: CommandType) -> str:
        return command.value


class ResponseData(BaseData):
    success: bool = True
    message: str = ''
    result: dict[str, str | int | float | bool] = Field(
        default_factory=dict,
    )


class TelemetryData(BaseData):
    test_field_1: float


# --- Hilfsfunktionen ---


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_or_create_identity(identity_path: Path) -> RNS.Identity:
    identity_path.parent.mkdir(parents=True, exist_ok=True)
    if identity_path.exists():
        identity = RNS.Identity.from_file(str(identity_path))
        if identity is not None:
            logger.info('Identity geladen: {}', identity.hexhash)
            return identity
        logger.warning('Identity-Datei defekt, erstelle neue: {}', identity_path)

    identity = RNS.Identity()
    identity.to_file(str(identity_path))
    logger.info('Neue Identity erstellt: {}', identity.hexhash)
    return identity


def _encode_payload(model: BaseModel) -> bytes:
    if _HAS_BRIDGE_PARSER:
        return _bridge_compress(model, type(model))
    raw = model.model_dump_json().encode('utf-8')
    compressed = zlib.compress(raw, level=6)
    return (b'Z1' + compressed) if len(compressed) < len(raw) else (b'R0' + raw)


def _decode_payload(raw: bytes, model_type: type[BaseModel]) -> BaseModel:
    if _HAS_BRIDGE_PARSER:
        return _bridge_decompress(raw, model_type)
    if len(raw) >= 2 and raw[:2] == b'Z1':
        payload = zlib.decompress(raw[2:])
    elif len(raw) >= 2 and raw[:2] == b'R0':
        payload = raw[2:]
    else:
        payload = raw
    data = json.loads(payload.decode('utf-8'))
    return model_type.model_validate(data)


# --- Announce-Verwaltung für Bridge-Ziele ---


class BridgeTargetRegistry:
    """Merkt sich die Destination-Hashes der Bridge aus empfangenen Announces."""

    def __init__(self, app_name: str) -> None:
        self._app_name = app_name
        self._lock = threading.Lock()
        self._targets: dict[str, bytes] = {}

    def register_announce(self, dest_hash: bytes, app_data: bytes | None) -> None:
        if not app_data:
            return
        tag = app_data.decode('utf-8', errors='ignore').strip()
        expected_prefix = f'{self._app_name}.'
        if not tag.startswith(expected_prefix):
            return
        channel = tag[len(expected_prefix):]
        if channel in ('response', 'telemetry'):
            with self._lock:
                self._targets[channel] = dest_hash
            logger.debug('Bridge-Ziel gelernt: {} -> {}', channel, dest_hash.hex())

    def get(self, channel: str) -> bytes | None:
        with self._lock:
            return self._targets.get(channel)


class RemoteAnnounceHandler:
    def __init__(self, registry: BridgeTargetRegistry) -> None:
        self.aspect_filter = None
        self._registry = registry

    def received_announce(
        self,
        destination_hash: bytes,
        announced_identity: RNS.Identity,
        app_data: bytes | None,
    ) -> None:
        self._registry.register_announce(destination_hash, app_data)


# --- Remote-Node ---


class RemoteNode:
    def __init__(
        self,
        node_name: str,
        app_name: str = 'ReticulumBridge',
        config_path: str | None = None,
        telemetry_interval_sec: float = 5.0,
        announce_interval_sec: float = 20.0,
    ) -> None:
        self.node_name = node_name
        self.app_name = app_name
        self._telemetry_interval = telemetry_interval_sec
        self._announce_interval = announce_interval_sec
        self._mode = 'normal'
        self._msg_seq = 0
        self._stop_event = threading.Event()
        self._state_lock = threading.Lock()

        self.reticulum = RNS.Reticulum(configdir=config_path)
        identity_path = (
            Path(config_path) / f'{node_name}_identity'
            if config_path
            else Path(RNS.Reticulum.configdir) / f'{node_name}_identity'
        )
        self.identity = _load_or_create_identity(identity_path)

        self._targets = BridgeTargetRegistry(app_name=self.app_name)
        self._announce_handler = RemoteAnnounceHandler(self._targets)
        RNS.Transport.register_announce_handler(self._announce_handler)

        self.command_dest = RNS.Destination(
            self.identity,
            RNS.Destination.IN,
            RNS.Destination.SINGLE,
            self.app_name,
            'command',
        )
        self.command_dest.set_proof_strategy(RNS.Destination.PROVE_ALL)
        self.command_dest.set_packet_callback(self._on_command_packet)

        logger.info(
            'RemoteNode "{}" bereit | command_dest={}',
            self.node_name,
            self.command_dest.hexhash,
        )

        self._announce_thread = threading.Thread(
            target=self._announce_loop,
            name='RemoteAnnounceLoop',
            daemon=True,
        )
        self._telemetry_thread = threading.Thread(
            target=self._telemetry_loop,
            name='RemoteTelemetryLoop',
            daemon=True,
        )

    def start(self) -> None:
        self._emit_announce()
        self._announce_thread.start()
        self._telemetry_thread.start()
        logger.success('RemoteNode "{}" gestartet.', self.node_name)

    def stop(self) -> None:
        if self._stop_event.is_set():
            return
        logger.info('RemoteNode "{}" wird beendet...', self.node_name)
        self._stop_event.set()
        self._announce_thread.join(timeout=2.0)
        self._telemetry_thread.join(timeout=2.0)
        logger.success('RemoteNode "{}" beendet.', self.node_name)

    def _next_id(self) -> int:
        with self._state_lock:
            self._msg_seq += 1
            return self._msg_seq

    def _emit_announce(self) -> None:
        try:
            self.command_dest.announce(app_data=self.node_name.encode('utf-8'))
            logger.debug('Announce gesendet für "{}"', self.node_name)
        except Exception as exc:
            logger.error('Fehler beim Announce: {}', exc)

    def _announce_loop(self) -> None:
        while not self._stop_event.wait(self._announce_interval):
            self._emit_announce()

    def _telemetry_loop(self) -> None:
        while True:
            with self._state_lock:
                interval = self._telemetry_interval
            if interval is None or interval <= 0:
                if self._stop_event.wait(1.0):
                    return
                continue
            if self._stop_event.wait(interval):
                return
            self._send_telemetry()

    def _collect_telemetry_value(self) -> float:
        # Hier echte Sensor-/Messwerte einbinden
        return round((time.monotonic() % 100.0), 2)

    def _send_telemetry(self) -> None:
        telemetry = TelemetryData(
            timestamp=_utc_now_iso(),
            id=self._next_id(),
            node_name=self.node_name,
            test_field_1=self._collect_telemetry_value(),
        )
        sent = self._send_to_bridge(channel='telemetry', aspect='telemetry', model=telemetry)
        if sent:
            logger.debug('Telemetrie gesendet (id={}, val={})', telemetry.id, telemetry.test_field_1)

    def _send_response(
        self,
        cmd_id: int,
        success: bool,
        message: str,
        result: dict[str, str | int | float | bool] | None = None,
    ) -> None:
        response = ResponseData(
            timestamp=_utc_now_iso(),
            id=cmd_id,
            node_name=self.node_name,
            success=success,
            message=message,
            result=result or {},
        )
        sent = self._send_to_bridge(channel='response', aspect='response', model=response)
        if not sent:
            logger.warning(
                'Antwort für cmd_id={} konnte nicht an Bridge gesendet werden (noch kein Announce/Pfad).',
                cmd_id,
            )

    def _send_to_bridge(self, channel: str, aspect: str, model: BaseModel) -> bool:
        dest_bytes = self._targets.get(channel)
        if dest_bytes is None:
            return False

        if not RNS.Transport.has_path(dest_bytes):
            RNS.Transport.request_path(dest_bytes)
            return False

        identity = RNS.Identity.recall(dest_bytes)
        if identity is None:
            return False

        out_dest = RNS.Destination(
            identity,
            RNS.Destination.OUT,
            RNS.Destination.SINGLE,
            self.app_name,
            aspect,
        )
        payload = _encode_payload(model)
        receipt = RNS.Packet(out_dest, payload).send()
        return receipt is not None

    def _on_command_packet(self, raw: bytes, packet: RNS.Packet) -> None:
        try:
            cmd = _decode_payload(raw, CommandData)
            if not isinstance(cmd, CommandData):
                raise ValueError('Unerwarteter Nachrichtentyp')
            logger.info(
                'Befehl empfangen: cmd={} id={} params={}',
                cmd.command.value,
                cmd.id,
                cmd.parameters,
            )
            success, message, result = self._execute_command(cmd)
            self._send_response(cmd_id=cmd.id, success=success, message=message, result=result)
        except Exception as exc:
            logger.error('Fehler beim Verarbeiten eines Befehlspakets: {}', exc)

    def _execute_command(
        self,
        cmd: CommandData,
    ) -> tuple[bool, str, dict[str, str | int | float | bool]]:
        ctype = cmd.command
        params = cmd.parameters

        if ctype == CommandType.ping:
            return True, 'pong', {'uptime_s': round(time.monotonic(), 1)}

        if ctype == CommandType.get_status:
            with self._state_lock:
                mode = self._mode
                interval = self._telemetry_interval
            return True, 'status ok', {
                'node_name': self.node_name,
                'mode': mode,
                'telemetry_interval_s': interval,
            }

        if ctype == CommandType.set_mode:
            new_mode = str(params.get('mode', 'normal'))
            with self._state_lock:
                self._mode = new_mode
            return True, f'mode set to {new_mode}', {'mode': new_mode}

        if ctype == CommandType.set_telemetry_interval:
            raw_interval = params.get('interval_sec', params.get('interval'))
            if raw_interval is None:
                return False, 'missing parameter interval_sec', {}
            new_interval = float(raw_interval)
            with self._state_lock:
                self._telemetry_interval = new_interval
            return True, 'telemetry interval updated', {'telemetry_interval_s': new_interval}

        if ctype == CommandType.dump_data:
            return True, 'data dump', {'entries': 1, 'sample': 42}

        if ctype == CommandType.dump_all_data:
            return True, 'full dump', {'entries': 5, 'mode': self._mode}

        if ctype == CommandType.reset_neighbour:
            return True, 'neighbour table reset', {'reset': True}

        if ctype == CommandType.get_signal_strength:
            return True, 'signal read', {'rssi_dbm': -78, 'snr_db': 6.5}

        if ctype == CommandType.get_peripheral_state:
            return True, 'peripheral state read', {'relay_1': False, 'sensor_ready': True}

        if ctype == CommandType.debug_log:
            level = str(params.get('level', 'info'))
            logger.log(
                level.upper() if level.upper() in {'INFO', 'WARNING', 'ERROR', 'DEBUG'} else 'INFO',
                'Debug-Log angefordert: {}', params,
            )
            return True, 'debug log emitted', {'level': level}

        if ctype == CommandType.reboot:
            threading.Thread(target=self._delayed_exit, daemon=True).start()
            return True, 'reboot scheduled', {'exit_code': 0}

        return False, f'unsupported command: {ctype.value}', {}

    def _delayed_exit(self) -> None:
        time.sleep(0.2)
        self.stop()
        sys.exit(0)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Reticulum Remote Node')
    parser.add_argument('--node-name', default='BalloonNode1', help='Name dieses Nodes')
    parser.add_argument('--app-name', default='ReticulumBridge', help='Reticulum App-Name')
    parser.add_argument('--config-path', default=None, help='Pfad zur RNS-Konfiguration')
    parser.add_argument(
        '--telemetry-interval',
        type=float,
        default=5.0,
        help='Telemetrie-Intervall in Sekunden (0 = deaktiviert)',
    )
    parser.add_argument(
        '--announce-interval',
        type=float,
        default=20.0,
        help='Announce-Intervall in Sekunden',
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    node = RemoteNode(
        node_name=args.node_name,
        app_name=args.app_name,
        config_path=args.config_path,
        telemetry_interval_sec=args.telemetry_interval,
        announce_interval_sec=args.announce_interval,
    )

    def _handle_sig(_signum: int, _frame: Any) -> None:
        node.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, _handle_sig)
    signal.signal(signal.SIGTERM, _handle_sig)

    node.start()
    try:
        while True:
            time.sleep(1.0)
    finally:
        node.stop()


if __name__ == '__main__':
    main()
