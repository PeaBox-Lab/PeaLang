# Standalone launcher

The standalone launcher is one file that runs PeaLang on a machine with no
Python installation. It bundles the current Python runtime and the complete
`pealang` package. It does **not** change the frozen language core and it is
not yet a native compiler: the Python runtime is still inside the artifact.

## Build

From the repository root:

```bash
python -m pip install PyInstaller==6.11.1
python scripts/build_standalone.py
```

The output is written to `build/standalone/`:

- Windows: `build\standalone\pea.exe`
- Linux/macOS: `build/standalone/pea`

The output directory is gitignored. Build on the target OS; the builder does
not cross-compile.

## Run

Windows:

```bat
build\standalone\pea.exe --help
build\standalone\pea.exe run examples\getting_started\hello.pea
```

Linux/macOS:

```bash
./build/standalone/pea --help
./build/standalone/pea run examples/getting_started/hello.pea
```

Expected output from the second command includes `Hello from PeaLang!` and
`x + 1 = 6`.

## Distribution

Copy just the launcher to the target machine, then pass the path to a `.pea`
file or project. No `pip install`, virtual environment, or Python installation
is needed on that machine. On Windows, the launcher uses the Python 3.10
runtime bundled by PyInstaller, so a current Visual C++ runtime may still be
required by the OS.

## Roadmap position

This is **R3a** in `docs/ONE_LANGUAGE_ROADMAP.md`. **R3b** — a native runtime
with no bundled Python — requires an explicit unfreeze of the frozen 3.0 core
and is not implemented here.
