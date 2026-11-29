"""Build a single-file PeaLang launcher.

The output is written to build/standalone/pea (pea.exe on Windows). That directory
is gitignored. The launcher bundles the current Python runtime and the full
pealang package, so the target machine does not need Python installed.

Usage:
    python scripts/build_standalone.py
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / 'scripts' / 'pea_standalone.py'
DIST = ROOT / 'build' / 'standalone'


def build(dist: Path = DIST) -> Path:
    """Build the launcher and return the executable path."""
    dist.mkdir(parents=True, exist_ok=True)
    work = dist / '_work'
    command = [
        sys.executable, '-m', 'PyInstaller',
        '--onefile', '--noconfirm', '--clean',
        '--name', 'pea',
        '--distpath', str(dist),
        '--workpath', str(work),
        '--specpath', str(work),
        '--collect-all', 'pealang',
        str(ENTRY),
    ]
    subprocess.run(command, cwd=str(ROOT), check=True)
    executable = dist / ('pea.exe' if os.name == 'nt' else 'pea')
    if not executable.is_file():
        raise RuntimeError(f'standalone launcher was not created: {executable}')
    return executable


if __name__ == '__main__':
    print(build())
