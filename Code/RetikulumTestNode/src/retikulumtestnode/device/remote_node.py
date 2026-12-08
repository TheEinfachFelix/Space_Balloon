from __future__ import annotations

import os
import time

try:
    import machine
except ImportError:
    machine = None

import urns.destination as rns_destination
import urns.identity as rns_identity
import urns.packet as rns_packet
import urns.reticulum as rns_core
import urns.transport as rns_transport

from codec import decode_payload, encode_payload
from models import CommandType, make_response, make_telemetry, utc_now_iso
import config


def _log(level, msg):
    print(f'[{level}] {msg}')


def _ensure_dir(path):
    parts = [p for p in path.replace('\\', '/').split('/') if p and p != '.']
    cur = ''
    for p in parts:
        cur = cur + '/' + p if cur else p
        try:
            os.mkdir(cur)
        except OSError:
            pass


def _file_exists(path):
    try:
        os.stat(path)
        return True
    except OSError:
        return False


def _load_or_create_identity(identity_path):
    parent = identity_path.rsplit('/', 1)[0] if '/' in identity_path else ''
    if parent:
        _ensure_dir(parent)

    if _file_exists(identity_path):
        identity = rns_identity.Identity.from_file(identity_path)
        if identity is not None:
            _log('INFO', 'Identity geladen: {}'.format(getattr(identity, 'hexhash', '?')))
            return identity
        _log('WARN', f'Identity-Datei defekt, erstelle neue: {identity_path}')

    identity = rns_identity.Identity()
    identity.to_file(identity_path)
    _log('INFO', 'Neue Identity erstellt: {}'.format(getattr(identity, 'hexhash', '?')))
    return identity


def sync_rtc_from_iso(ts_str):
    if machine is None or not ts_str or not isinstance(ts_str, str):
        return False
    try:
        # Erwartet z. B. "2026-12-08T20:28:15Z" oder "2026-12-08T20:28:15.123+00:00"
        date_part, time_part = ts_str.strip().split('T', 1)
        year, month, day = (int(x) for x in date_part.split('-')[:3])

        for sep in ('Z', '+', '-'):
            if sep in time_part and time_part.index(sep) > 0:
                time_part = time_part.split(sep, 1)[0]
                break
        if '.' in time_part:
            time_part = time_part.split('.', 1)[0]

        h_str, m_str, s_str = time_part.split(':')[:3]
        hour = int(h_str)
        minute = int(m_str)
        second = int(s_str)

        rtc = machine.RTC()
        rtc.datetime((year, month, day, 0, hour, minute, second, 0))
        return True
    except Exception:
        return False


class BridgeTargetRegistry:
    def __init__(self, app_name):
        self._app_name = app_name
        self._targets = {}

    def register_announce(self, dest_hash, app_data):
        if not app_data:
            return
        try:
            if isinstance(app_data, memoryview):
                raw = bytes(app_data)
            elif isinstance(app_data, (bytes, bytearray)):
                raw = bytes(app_data)
            elif isinstance(app_data, str):
                raw = app_data.encode('utf-8')
            else:
                return

            marker = (self._app_name + '.').encode('utf-8')
            idx = raw.rfind(marker)
            if idx == -1:
                return

            tail = raw[idx + len(marker):].decode('utf-8', 'ignore').strip()
            channel = tail.split('\x00', 1)[0].strip()
            if channel in ('response', 'telemetry'):
                self._targets[channel] = bytes(dest_hash)
        except Exception as exc:
            _log('WARN', f'Fehler beim Parsen von app_data: {exc}')

    def get(self, channel):
        return self._targets.get(channel)


class RemoteAnnounceHandler:
    def __init__(self, registry):
        self.aspect_filter = None
        self._registry = registry

    def __call__(self, *args, **kwargs):
        dest_hash = args[0] if len(args) > 0 else kwargs.get('destination_hash')
        identity = args[1] if len(args) > 1 else kwargs.get('announced_identity')
        app_data = args[2] if len(args) > 2 else kwargs.get('app_data')

        if app_data is not None and not isinstance(app_data, (bytes, bytearray, memoryview, str)):
            for attr in ('app_data', 'data', 'payload'):
                if hasattr(app_data, attr):
                    val = getattr(app_data, attr)
                    if isinstance(val, (bytes, bytearray, memoryview, str)):
                        app_data = val
                        break

        return self.received_announce(dest_hash, identity, app_data)

    def received_announce(self, destination_hash, announced_identity, app_data):
        self._registry.register_announce(destination_hash, app_data)


class RemoteNode:
    def __init__(
        self,
        node_name,
        app_name='ReticulumBridge',
        storage_dir='/rns',
        telemetry_interval_sec=5.0,
        announce_interval_sec=20.0,
    ):
        self.node_name = node_name
        self.app_name = app_name
        self.storage_dir = (storage_dir or '/rns').rstrip('/')
        self._telemetry_interval_ms = int(float(telemetry_interval_sec) * 1000)
        self._announce_interval_ms = int(float(announce_interval_sec) * 1000)
        self._mode = 'normal'
        self._msg_seq = 0
        self._running = False
        self._reboot_at_ms = None

        _ensure_dir(self.storage_dir)

        if config.RNS_CONFIG_PATH:
            self.reticulum = rns_core.Reticulum(config.RNS_CONFIG_PATH)
        else:
            self.reticulum = rns_core.Reticulum()
        self.reticulum.setup_interfaces()

        identity_path = f'{self.storage_dir}/{node_name}_identity'
        self.identity = _load_or_create_identity(identity_path)

        self._targets = BridgeTargetRegistry(app_name=self.app_name)
        self._announce_handler = RemoteAnnounceHandler(self._targets)
        rns_transport.Transport.register_announce_handler(self._announce_handler)

        self.command_dest = rns_destination.Destination(
            self.identity,
            rns_destination.Destination.IN,
            rns_destination.Destination.SINGLE,
            self.app_name,
            'command',
        )
        self.command_dest.set_proof_strategy(rns_destination.Destination.PROVE_ALL)
        self.command_dest.set_packet_callback(self._on_command_packet)

        _log(
            'INFO',
            'RemoteNode "{}" bereit | command_dest={}'.format(
                self.node_name, getattr(self.command_dest, 'hexhash', '?'),
            ),
        )

        now = time.ticks_ms()
        self._last_announce_ms = now
        self._last_telemetry_ms = now

    def start(self):
        self._running = True
        self._emit_announce()
        self._last_announce_ms = time.ticks_ms()
        self._last_telemetry_ms = time.ticks_ms()
        _log('INFO', f'RemoteNode "{self.node_name}" gestartet.')

    def stop(self):
        if not self._running:
            return
        _log('INFO', f'RemoteNode "{self.node_name}" wird beendet...')
        self._running = False
        _log('INFO', f'RemoteNode "{self.node_name}" beendet.')

    def step(self):
        if not self._running:
            return
        now = time.ticks_ms()

        if self._reboot_at_ms is not None:
            if time.ticks_diff(now, self._reboot_at_ms) >= 0:
                self.stop()
                if machine is not None:
                    machine.reset()
            return

        if self._announce_interval_ms > 0:
            if time.ticks_diff(now, self._last_announce_ms) >= self._announce_interval_ms:
                self._last_announce_ms = now
                self._emit_announce()

        if self._telemetry_interval_ms > 0:
            if time.ticks_diff(now, self._last_telemetry_ms) >= self._telemetry_interval_ms:
                self._last_telemetry_ms = now
                self._send_telemetry()

    def _next_id(self):
        self._msg_seq += 1
        return self._msg_seq

    def _emit_announce(self):
        try:
            self.command_dest.announce(app_data=self.node_name.encode('utf-8'))
            _log('DEBUG', f'Announce gesendet fuer "{self.node_name}"')
        except Exception as exc:
            _log('ERROR', f'Fehler beim Announce: {exc}')

    def _collect_telemetry_value(self):
        return round((time.ticks_ms() % 100000) / 1000.0, 2)

    def _send_telemetry(self):
        telemetry = make_telemetry(
            timestamp=utc_now_iso(),
            msg_id=self._next_id(),
            node_name=self.node_name,
            test_field_1=self._collect_telemetry_value(),
        )
        sent = self._send_to_bridge('telemetry', 'telemetry', telemetry)
        if sent:
            _log(
                'DEBUG',
                'Telemetrie gesendet (id={}, val={})'.format(
                    telemetry['id'], telemetry['test_field_1'],
                ),
            )

    def _send_response(self, cmd_id, success, message, result=None):
        response = make_response(
            timestamp=utc_now_iso(),
            msg_id=cmd_id,
            node_name=self.node_name,
            success=success,
            message=message,
            result=result or {},
        )
        sent = self._send_to_bridge('response', 'response', response)
        if not sent:
            _log(
                'WARN',
                'Antwort fuer cmd_id={} konnte nicht gesendet werden (kein Ziel/Pfad).'.format(
                    cmd_id,
                ),
            )

    def _send_to_bridge(self, channel, aspect, data_dict):
        dest_bytes = self._targets.get(channel)
        if dest_bytes is None:
            return False

        if not rns_transport.Transport.has_path(dest_bytes):
            rns_transport.Transport.request_path(dest_bytes)
            return False

        identity = rns_identity.Identity.recall(dest_bytes)
        if identity is None:
            return False

        out_dest = rns_destination.Destination(
            identity,
            rns_destination.Destination.OUT,
            rns_destination.Destination.SINGLE,
            self.app_name,
            aspect,
        )
        payload = encode_payload(data_dict)
        receipt = rns_packet.Packet(out_dest, payload).send()
        return receipt is not None

    def _on_command_packet(self, raw, packet):
        try:
            cmd = decode_payload(raw)
            ts = cmd.get('timestamp')
            if ts:
                sync_rtc_from_iso(ts)
            ctype = cmd.get('command', CommandType.PING)
            cmd_id = int(cmd.get('id', 0))
            params = cmd.get('parameters')
            if not isinstance(params, dict):
                params = {}

            _log('INFO', f'Befehl empfangen: cmd={ctype} id={cmd_id} params={params}')
            success, message, result = self._execute_command(ctype, params)
            self._send_response(cmd_id=cmd_id, success=success, message=message, result=result)
        except Exception as exc:
            _log('ERROR', f'Fehler beim Verarbeiten eines Befehlspakets: {exc}')

    def _execute_command(self, ctype, params):
        if ctype == CommandType.PING:
            return True, 'pong', {'uptime_ms': time.ticks_ms()}

        if ctype == CommandType.GET_STATUS:
            return True, 'status ok', {
                'node_name': self.node_name,
                'mode': self._mode,
                'telemetry_interval_s': self._telemetry_interval_ms / 1000.0,
            }

        if ctype == CommandType.SET_MODE:
            new_mode = str(params.get('mode', 'normal'))
            self._mode = new_mode
            return True, f'mode set to {new_mode}', {'mode': new_mode}

        if ctype == CommandType.SET_TELEMETRY_INTERVAL:
            raw_interval = params.get('interval_sec', params.get('interval'))
            if raw_interval is None:
                return False, 'missing parameter interval_sec', {}
            new_interval = float(raw_interval)
            self._telemetry_interval_ms = int(new_interval * 1000)
            return True, 'telemetry interval updated', {'telemetry_interval_s': new_interval}

        if ctype == CommandType.DUMP_DATA:
            return True, 'data dump', {'entries': 1, 'sample': 42}

        if ctype == CommandType.DUMP_ALL_DATA:
            return True, 'full dump', {'entries': 5, 'mode': self._mode}

        if ctype == CommandType.RESET_NEIGHBOUR:
            return True, 'neighbour table reset', {'reset': True}

        if ctype == CommandType.GET_SIGNAL_STRENGTH:
            return True, 'signal read', {'rssi_dbm': -78, 'snr_db': 6.5}

        if ctype == CommandType.GET_PERIPHERAL_STATE:
            return True, 'peripheral state read', {'relay_1': False, 'sensor_ready': True}

        if ctype == CommandType.DEBUG_LOG:
            level = str(params.get('level', 'info')).upper()
            if level not in ('INFO', 'WARN', 'WARNING', 'ERROR', 'DEBUG'):
                level = 'INFO'
            _log(level, f'Debug-Log angefordert: {params}')
            return True, 'debug log emitted', {'level': level.lower()}

        if ctype == CommandType.REBOOT:
            self._reboot_at_ms = time.ticks_add(time.ticks_ms(), 200)
            return True, 'reboot scheduled', {'exit_code': 0}

        return False, f'unsupported command: {ctype}', {}
