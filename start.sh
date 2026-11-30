#!/usr/bin/env sh
# One-command PeaLang setup and launcher for Linux, macOS, and other POSIX shells.
set -eu

cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
if ! "$PYTHON" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)' >/dev/null 2>&1; then
    echo "PeaLang needs Python 3.10 or newer; set PYTHON to a suitable interpreter." >&2
    exit 1
fi

if [ -x .venv/bin/python ]; then
    PY=.venv/bin/python
elif [ -x .venv/Scripts/python.exe ]; then
    PY=.venv/Scripts/python.exe
else
    echo "Creating .venv with $PYTHON ..."
    "$PYTHON" -m venv .venv
    if [ -x .venv/bin/python ]; then
        PY=.venv/bin/python
    elif [ -x .venv/Scripts/python.exe ]; then
        PY=.venv/Scripts/python.exe
    else
        echo "Could not create a usable virtual environment." >&2
        exit 1
    fi
fi
echo "Installing PeaLang into .venv ..."
"$PY" -m pip install --disable-pip-version-check --upgrade pip >/dev/null

WHEEL=$(find dist -maxdepth 1 -type f -name 'pealang-*-py3-none-any.whl' 2>/dev/null | sort | tail -n 1 || true)
if [ -n "$WHEEL" ]; then
    "$PY" -m pip install --disable-pip-version-check "$WHEEL" >/dev/null
else
    "$PY" -m pip install --disable-pip-version-check -e . >/dev/null
fi

if [ "$#" -eq 0 ]; then
    "$PY" -m pealang.cli --help
    "$PY" -m pealang.cli run examples/getting_started/hello.pea
    echo
    echo "Ready. Activate with: . .venv/bin/activate"
    echo "Then run: pea run your_script.pea"
    exit 0
fi

exec "$PY" -m pealang.cli "$@"
