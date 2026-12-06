from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

MIP_PACKAGES: list[str] = [
    # Nur echte mip-Pakete eintragen (z. B. "lora-sx126x", "lora-sync")
]
# Native .mpy-Dateien für den Ziel-Chip (z. B. ESP32-S3: *_xtensawin.mpy)
NATIVE_MPY_FILES: list[str] = [
    'ed25519_iram.mpy',
    'ed25519_fast_xtensawin.mpy',
    'bz2_fast_xtensawin.mpy',
]


def _copy_clean_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(
        src,
        dst,
        ignore=shutil.ignore_patterns('__pycache__', '.DS_Store', '*.pyc'),
    )


def sync_urns_from_repo(repo_dir: Path, source_dir: Path, lib_dir: Path, mpy_files: list[str]) -> int:
    urns_src = repo_dir / 'firmware' / 'urns'
    urns_dst = source_dir / 'urns'

    if not urns_src.is_dir():
        print(f"urns-Ordner im Repo nicht gefunden: {urns_src}", file=sys.stderr)
        return 1

    _copy_clean_tree(urns_src, urns_dst)
    lib_dir.mkdir(parents=True, exist_ok=True)

    repo_lib_dir = repo_dir / 'firmware' / 'lib'
    for mpy_name in mpy_files:
        mpy_src = repo_lib_dir / mpy_name
        if not mpy_src.exists():
            print(f".mpy nicht gefunden: {mpy_src}", file=sys.stderr)
            return 1
        shutil.copy2(mpy_src, lib_dir / mpy_name)

    return 0


def install_packages(project_root: Path, target_dir: Path, packages: list[str]) -> int:
    if not packages:
        return 0

    target_dir.mkdir(parents=True, exist_ok=True)
    for pkg in packages:
        cmd = [
            'mpremote',
            'connect',
            'auto',
            'mip',
            'install',
            '--target',
            str(target_dir),
            pkg,
        ]
        result = subprocess.run(cmd, cwd=project_root)
        if result.returncode != 0:
            return result.returncode
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description='Upload and run MicroPython project')
    parser.add_argument(
        '--install-libs',
        action='store_true',
        help='Kopiert urns/.mpy aus dem Repo und installiert MIP_PACKAGES nach device/lib',
    )
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[2]
    source_dir = project_root / 'src' / 'retikulumtestnode' / 'device'
    urns_repo_dir = project_root / 'micropython-reticulum'
    lib_dir = source_dir / 'lib'
    entrypoint = source_dir / 'main.py'

    if not source_dir.is_dir():
        print(f"Ordner nicht gefunden: {source_dir}", file=sys.stderr)
        return 1

    if args.install_libs:
        rc = sync_urns_from_repo(urns_repo_dir, source_dir, lib_dir, NATIVE_MPY_FILES)
        if rc != 0:
            return rc

        rc = install_packages(project_root, lib_dir, MIP_PACKAGES)
        if rc != 0:
            return rc

    if not entrypoint.exists():
        print(f"Einstiegspunkt nicht gefunden: {entrypoint}", file=sys.stderr)
        return 1

    cmd = [
        'mpremote',
        'connect',
        'auto',
        'fs',
        'cp',
        '-r',
        f"{source_dir}{Path('/')}.",
        ':',
        '+',
        'run',
        str(entrypoint),
    ]

    result = subprocess.run(cmd, cwd=project_root)
    return result.returncode


if __name__ == '__main__':
    sys.exit(main())
