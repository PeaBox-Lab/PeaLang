"""Compile the supported PeaLang native IR subset into a real executable.

This is R3b-1, not a complete R3b runtime. It uses the existing C emitter and a
pinned Zig compiler to produce a Python-free binary for programs the fast native
subset supports. Unsupported programs fail closed: no binary, no PASS evidence.
The evidence always says ``ga_status: NO-GO`` and ``r3b_complete: false``.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pealang import __version__ as VERSION  # noqa: E402
from pealang.compiler import compile_source_to_bytecode  # noqa: E402
from pealang.native_backend import NATIVE_FORMAT, compile_native  # noqa: E402
from pealang.vm import VirtualMachine  # noqa: E402

FORMAT = 'pealang-native-binary-v1'
ZIG_VERSION = '0.13.0'
PYTHON_MARKERS = (b'libpython', b'python3', b'pyinstaller', b'pyi-')
SCOPE = ('real native executable for the supported fast-interpreter subset; '
         'not the full R3b runtime, not a public-index claim, and not GA')
MAX_EXCERPT = 4000


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(65536), b''):
            digest.update(block)
    return digest.hexdigest()


def display(path: Path) -> str:
    path = Path(path)
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path.resolve())


def scrub(value, work: Path):
    if isinstance(value, str):
        return (value.replace(str(Path(sys.executable)), '<python>')
                     .replace(str(ROOT), '<repo>')
                     .replace(str(work), '<work>'))
    if isinstance(value, list):
        return [scrub(item, work) for item in value]
    if isinstance(value, dict):
        return {key: scrub(item, work) for key, item in value.items()}
    return value


def run(argv, cwd: Path, work: Path, env: dict | None = None) -> dict:
    args = [str(item) for item in argv]
    try:
        result = subprocess.run(args, cwd=str(cwd), env=env, capture_output=True,
                                text=True, check=False)
        stdout, stderr, code = result.stdout, result.stderr, result.returncode
    except OSError as exc:
        stdout, stderr, code = '', str(exc), 127
    for name, text in (('stdout', stdout), ('stderr', stderr)):
        if len(text) > MAX_EXCERPT:
            text = (text[:MAX_EXCERPT]
                    + f'\n... truncated {len(text) - MAX_EXCERPT} characters ...\n')
        if name == 'stdout':
            stdout = text
        else:
            stderr = text
    return {'argv': scrub(args, work), 'returncode': code,
            'stdout': scrub(stdout, work), 'stderr': scrub(stderr, work)}


def compiler_version(work: Path) -> dict:
    if importlib.util.find_spec('ziglang') is None:
        return {'available': False, 'version': None,
                'reason': 'install ziglang==0.13.0'}
    result = run([sys.executable, '-m', 'ziglang', 'version'], ROOT, work)
    version = result['stdout'].strip() if result['returncode'] == 0 else None
    return {'available': version is not None, 'version': version,
            'command': result}


def canonical_lines(lines) -> list[str]:
    """Compare VM and C output without treating ``2`` and ``2.0`` as drift."""
    canonical = []
    for line in lines:
        text = str(line).strip()
        try:
            value = float(text)
        except ValueError:
            canonical.append(text)
            continue
        canonical.append(str(int(value)) if value.is_integer() else repr(value))
    return canonical


def python_vm_output(source: str) -> list[str]:
    output: list[object] = []
    VirtualMachine(output.append).run(compile_source_to_bytecode(source))
    return [str(value) for value in output]


def python_markers(path: Path) -> list[str]:
    data = path.read_bytes().lower()
    return [marker.decode('ascii') for marker in PYTHON_MARKERS if marker in data]


def clean_failure(work: Path, binary: Path, evidence: Path, reason: str,
                  **fields) -> dict:
    binary.unlink(missing_ok=True)
    evidence.unlink(missing_ok=True)
    result = {'format': FORMAT, 'version': VERSION, 'status': 'FAIL',
              'ga_status': 'NO-GO', 'reason': reason, 'r3b_complete': False}
    result.update(fields)
    return result


def build(source: Path, binary: Path, evidence: Path) -> dict:
    """Build and verify one native subset artifact; retain PASS evidence only."""
    binary = binary.resolve()
    evidence = evidence.resolve()
    if binary.suffix == '' and os.name == 'nt':
        binary = binary.with_suffix('.exe')
    work = binary.parent
    work.mkdir(parents=True, exist_ok=True)
    evidence.parent.mkdir(parents=True, exist_ok=True)

    if not source.is_file():
        return clean_failure(work, binary, evidence, 'source-file-missing',
                             source=display(source))
    source_text = source.read_text(encoding='utf-8')
    module = compile_source_to_bytecode(source_text)
    artifact = compile_native(module)
    if not artifact.supported or artifact.format != NATIVE_FORMAT:
        return clean_failure(
            work, binary, evidence, 'unsupported-native-subset',
            source=display(source), artifact_digest=artifact.digest,
            note='program needs the full VM or R3b dispatch; no C-native binary was produced')

    compiler = compiler_version(work)
    if not compiler['available'] or compiler['version'] != ZIG_VERSION:
        return clean_failure(
            work, binary, evidence, 'compiler-unavailable-or-unpinned',
            source=display(source), compiler=compiler,
            expected_compiler_version=ZIG_VERSION)

    c_path = work / f'{binary.stem}.c'
    c_path.write_text(artifact.source, encoding='utf-8')
    compile_command = run(
        [sys.executable, '-m', 'ziglang', 'cc', '-O2',
         '-o', str(binary), str(c_path)], ROOT, work)
    if compile_command['returncode'] != 0 or not binary.is_file():
        return clean_failure(work, binary, evidence, 'compiler-failed',
                             source=display(source), c_source=display(c_path),
                             command=compile_command)

    markers = python_markers(binary)
    if markers:
        return clean_failure(work, binary, evidence, 'python-runtime-markers',
                             source=display(source), binary=display(binary),
                             markers=markers)

    # Run with no discoverable tools. The absolute binary path and standard
    # system libraries remain available, but PATH cannot supply a Python
    # interpreter or helper executable.
    native_env = {'PATH': ''}
    if os.name == 'nt':
        native_env['SYSTEMROOT'] = os.environ.get('SYSTEMROOT', r'C:\Windows')
    with tempfile.TemporaryDirectory(prefix='pea-r3b-run-') as scratch:
        executed = run([str(binary)], Path(scratch), work, env=native_env)
    executed['environment_policy'] = (
        'PATH emptied; SYSTEMROOT preserved on Windows only')
    baseline = python_vm_output(source_text)
    native_output = executed['stdout'].splitlines()
    parity = (executed['returncode'] == 0
              and canonical_lines(native_output) == canonical_lines(baseline))
    if not parity:
        return clean_failure(
            work, binary, evidence, 'parity-failed', source=display(source),
            binary=display(binary), command=executed,
            baseline_output=baseline, native_output=native_output)

    payload = {
        'format': FORMAT,
        'version': VERSION,
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'PASS',
        'ga_status': 'NO-GO',
        'native_status': 'SUBSET-NATIVE',
        'r3b_complete': False,
        'scope': SCOPE,
        'environment': {'platform': platform.platform(),
                        'python_build_host': sys.version,
                        'compiler': f'ziglang=={ZIG_VERSION}',
                        'compiler_version': compiler['version']},
        'native_execution_environment': {
            'PATH': '',
            'policy': 'PATH emptied; SYSTEMROOT preserved on Windows only',
        },
        'source': {'path': display(source), 'sha256': sha256(source)},
        'native': {
            'binary': display(binary),
            'sha256': sha256(binary),
            'c_source': display(c_path),
            'c_sha256': sha256(c_path),
            'artifact_digest': artifact.digest,
            'instructions': len(artifact.instructions),
        },
        'python_marker_scan': {
            'markers': [],
            'policy': ('byte scan for known CPython/PyInstaller markers; '
                       'not a full dependency or provenance audit'),
        },
        'parity': {'ok': True, 'baseline_output': baseline,
                   'native_output': native_output,
                   'comparison': 'numeric strings canonicalized (2 == 2.0)'},
        'commands': {'compiler_version': compiler['command'],
                     'compile': compile_command, 'execute': executed},
        'policy': ('real compile and real execution only; no synthetic PASS, '
                   'no approval, no GA claim'),
    }
    evidence.write_text(json.dumps(scrub(payload, work), indent=2,
                                   sort_keys=True) + '\n', encoding='utf-8')
    return {'status': 'PASS', 'ga_status': 'NO-GO',
            'native_status': 'SUBSET-NATIVE', 'r3b_complete': False,
            'binary': display(binary), 'evidence': display(evidence),
            'sha256': sha256(binary), 'parity': True}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='build_native_binary')
    parser.add_argument('--source', default='examples/native/loop.pea')
    parser.add_argument('--output', default='build/native-r3b/loop')
    parser.add_argument('--evidence',
                        default='reports/native-r3b/loop-native.json')
    args = parser.parse_args(argv)

    source = (ROOT / args.source).resolve()
    binary = (ROOT / args.output).resolve()
    evidence = (ROOT / args.evidence).resolve()
    result = build(source, binary, evidence)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
