# One-command local start

These scripts are the fastest way to go from a clone to a running PeaLang
program. They create `.venv`, install the tracked wheel (or fall back to an
editable source install), then launch the CLI. They do not change the frozen
language core.

## Windows

Double-click `start.bat`, or run it in Command Prompt:

```bat
start.bat
start.bat run examples\getting_started\hello.pea
start.bat eval -e "print 1 + 2"
```

With no arguments, the script prints CLI help and runs the hello example. With
arguments, it passes them straight to `pea`.

## Linux and macOS

```sh
chmod +x start.sh      # only needed once after cloning
./start.sh
./start.sh run examples/getting_started/hello.pea
./start.sh eval -e 'print 1 + 2'
```

Set `PYTHON=python3.11 ./start.sh ...` to select a specific interpreter.

## What to expect

The first run installs `pip` and PeaLang into `.venv`; later runs reuse that
environment. To activate it manually afterward:

- Windows: `.venv\Scripts\activate.bat`
- Linux/macOS: `. .venv/bin/activate`

The scripts prefer `dist/pealang-<version>-py3-none-any.whl` when present. If no
wheel exists, they install from source instead. No registry credentials are
needed, and nothing is published.

## Scope

This is the R2b distribution convenience layer. It is not a new CLI command or
language feature. Registry installation, signed artifacts, and clean-machine
evidence remain separate R2 work; GA is still `NO-GO`.
