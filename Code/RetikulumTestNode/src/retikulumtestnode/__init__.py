from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main() -> int:
    project_root = Path(__file__).resolve().parents[2]
    # Passe den Pfad an, falls dein MicroPython-Skript woanders liegt (z. B. device/main.py)
    script_path = project_root / 'src' / 'retikulumtestnode' / 'main.py'

    if not script_path.exists():
        print(f"Datei nicht gefunden: {script_path}", file=sys.stderr)
        return 1

    # Kopiert das Skript als :main.py auf das Board und führt es direkt aus
    cmd = [
        'mpremote',
        'connect',
        'auto',
        'cp',
        str(script_path),
        ':main.py',
        '+',
        'run',
        str(script_path),
    ]

    result = subprocess.run(cmd, cwd=project_root)
    return result.returncode
