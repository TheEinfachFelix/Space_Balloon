from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

MIP_PACKAGES: list[str] = []
NATIVE_MPY_FILES: list[str] = [
    'ed25519_iram.mpy',
    'ed25519_fast_xtensawin.mpy',
    'bz2_fast_xtensawin.mpy',
]


def _mpremote(cwd: Path, port: str, *args: str, timeout: float | None = 30.0) -> int:
    return subprocess.run(
        [sys.executable, '-m', 'mpremote', 'connect', port, *args],
        cwd=cwd,
        timeout=timeout,
    ).returncode


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', default='auto')
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[2]
    src = root / 'src' / 'retikulumtestnode' / 'device'
    lib = src / 'lib'
    port = args.port

    if not (src / 'main.py').exists():
        print(f"Fehlt: {src / 'main.py'}", file=sys.stderr)
        return 1

    urns_src = root / 'micropython-reticulum' / 'firmware' / 'urns'
    if urns_src.is_dir():
        urns_dst = src / 'urns'
        shutil.rmtree(urns_dst, ignore_errors=True)
        shutil.copytree(urns_src, urns_dst, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        lib.mkdir(parents=True, exist_ok=True)
        for name in NATIVE_MPY_FILES:
            shutil.copy2(root / 'micropython-reticulum' / 'firmware' / 'lib' / name, lib / name)

    for pkg in MIP_PACKAGES:
        if _mpremote(root, port, 'mip', 'install', '--target', str(lib), pkg) != 0:
            return 1

    # Laufenden Code unterbrechen und Dateien kopieren
    _mpremote(root, port, 'exec', 'pass', timeout=10.0)
    if _mpremote(root, port, 'fs', 'cp', '-r', '--force', f"{src}/.", ':', timeout=600.0) != 0:
        return 1

    # Soft-Reset über mpremote (ohne machine.reset()-Hänger) und REPL öffnen
    _mpremote(root, port, 'soft-reset', timeout=None)
    time.sleep(1.5)
    return _mpremote(root, port, 'repl', timeout=None)


if __name__ == '__main__':
    sys.exit(main())
