from __future__ import annotations

import json


_z = None


def encode_payload(data_dict):
    return json.dumps(data_dict).encode('utf-8')


def decode_payload(raw):
    if isinstance(raw, memoryview):
        raw = bytes(raw)

    if len(raw) >= 2 and raw[:2] == b'Z1':
        if _z is None or not hasattr(_z, 'decompress'):
            raise RuntimeError('Z1 payload empfangen, aber kein zlib/uzlib verfuegbar')
        payload = _z.decompress(raw[2:])
    elif len(raw) >= 2 and raw[:2] == b'R0':
        payload = raw[2:]
    else:
        payload = raw

    if isinstance(payload, (bytes, bytearray)):
        payload = payload.decode('utf-8')
    obj = json.loads(payload)
    if not isinstance(obj, dict):
        raise ValueError('Erwarte JSON-Objekt')
    return obj
