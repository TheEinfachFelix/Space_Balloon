from __future__ import annotations

import time


class CommandType:
    PING = 'ping'
    GET_STATUS = 'get_status'
    SET_MODE = 'set_mode'
    REBOOT = 'reboot'
    DUMP_ALL_DATA = 'dump_all'
    DUMP_DATA = 'dump'
    SET_TELEMETRY_INTERVAL = 'set_telemetry_interval'
    RESET_NEIGHBOUR = 'reset_neighbour'
    DEBUG_LOG = 'debug_log'
    GET_SIGNAL_STRENGTH = 'get_sig_strength'
    GET_PERIPHERAL_STATE = 'get_peripheral_state'


def utc_now_iso():
    # Fallback auf epoch/uptime, falls RTC nicht synchronisiert ist
    try:
        tm = time.gmtime()
        return '{:04d}-{:02d}-{:02d}T{:02d}:{:02d}:{:02d}Z'.format(
            tm[0], tm[1], tm[2], tm[3], tm[4], tm[5],
        )
    except Exception:
        return f'T+{time.ticks_ms()}ms'


def make_command(timestamp, msg_id, node_name, command=CommandType.PING, parameters=None):
    return {
        'timestamp': timestamp,
        'id': int(msg_id),
        'node_name': str(node_name),
        'command': str(command),
        'parameters': parameters if isinstance(parameters, dict) else {},
    }


def make_response(timestamp, msg_id, node_name, success=True, message='', result=None):
    return {
        'timestamp': timestamp,
        'id': int(msg_id),
        'node_name': str(node_name),
        'success': bool(success),
        'message': str(message),
        'result': result if isinstance(result, dict) else {},
    }


def make_telemetry(timestamp, msg_id, node_name, test_field_1):
    return {
        'timestamp': timestamp,
        'id': int(msg_id),
        'node_name': str(node_name),
        'test_field_1': float(test_field_1),
    }
