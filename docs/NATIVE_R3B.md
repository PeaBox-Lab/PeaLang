# R3b native runtime — subset build

The core unfreeze decision for R3b was granted by the user on 2026-11-30. It
permits R3b work to change the 3.0 core if a phase needs to. R3b-1 deliberately
does **not** do that: the frozen digest, public API snapshot, `SECTIONS`, and
release metrics stay unchanged.

This phase is **not a full native runtime** and is not a full R3b runtime. It builds
a real native executable for the small fast-interpreter subset already covered
by `pealang.native_backend`. Programs with calls, imports, exceptions, modules,
or the current `hello.pea` example still fall back to the Python VM and are not
claimed as native.

## Build

Install the pinned compiler package and build the subset example:

```bash
python -m pip install ziglang==0.13.0
python scripts/build_native_binary.py
```

The script:

1. compiles `examples/native/loop.pea` to the existing `pea-native-ir-v1`;
2. emits the existing C source artifact;
3. compiles it with `python -m ziglang cc -O2` into `build/native-r3b/loop`
   (`loop.exe` on Windows);
4. runs the binary with an empty `PATH` and compares its output to the Python VM;
5. scans the binary for `libpython`, `python3`, `PyInstaller`, and `pyi-` markers;
6. writes PASS evidence only when compilation, execution, parity, and the marker
   scan all succeed.

Run it directly with no Python on `PATH`:

```bat
build\native-r3b\loop.exe
```

```bash
./build/native-r3b/loop
```

Expected output is `0`, `1`, `2`.

## Evidence

`reports/native-r3b/loop-native.json` contains real command records, source and
binary hashes, the C source hash, compiler version, native artifact digest, and
parity output. It always includes:

- `status: PASS` only after a real build and run;
- `ga_status: NO-GO`;
- `native_status: SUBSET-NATIVE`;
- `r3b_complete: false`;
- `python_marker_scan.markers: []`;
- `native_execution_environment.PATH: ""`.

The marker scan is a byte scan for known CPython/PyInstaller markers. It is not a
full dependency or provenance audit. A native binary can still be wrong,
incomplete, or unsuitable for release. No approval or GA claim is created here.

Unsupported programs fail closed: the script removes stale binary and evidence
files and reports `status: FAIL` with `reason: unsupported-native-subset`.

## CI

`.github/workflows/native-r3b.yml` runs by `workflow_dispatch` on Ubuntu,
Windows, and macOS with `ziglang==0.13.0`, builds the subset binary, runs the
tests, and uploads the binary and evidence. It does not publish or sign
anything.

## What remains before R3b is complete

- full bytecode coverage: calls, closures, imports, exceptions, iterators,
  object/index operations, async, resource scopes, and stdlib bindings;
- a native front end or PEAC loader so source does not need CPython to compile;
- CLI parity for `pea run`, `pea build`, and diagnostics in the native binary;
- cross-OS differential tests against the Python runtime;
- independent binary/dependency inspection, SBOM/provenance, and named approval.

Until those exist, the R3a PyInstaller launcher remains a packaged launcher that
still contains Python. GA remains `NO-GO`.
