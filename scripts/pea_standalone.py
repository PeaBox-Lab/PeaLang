"""Entry point for the one-file PeaLang launcher.

This file is bundled by scripts/build_standalone.py. It starts the normal CLI,
so a standalone build has exactly the same commands as `python -m pealang.cli`.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pealang.cli import main  # noqa: E402


if __name__ == '__main__':
    raise SystemExit(main())
