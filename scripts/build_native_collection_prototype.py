"""Build a real Python-free executable for the private R3b-2 collection prototype.

This is a private, opt-in phase. It does not change the public native backend,
does not register new public API, and does not complete R3b. It compiles the
collection/index prototype IR to C, builds it with pinned ``ziglang==0.13.0``,
runs it with an empty ``PATH``, and retains evidence only when Python VM parity
and the Python-marker scan both pass. Evidence always says ``ga_status: NO-GO``
and ``r3b_complete: false``.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for candidate in (ROOT, SCRIPTS):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from build_native_binary import (  # noqa: E402
    ZIG_VERSION,
    canonical_lines,
    compiler_version,
    display,
    python_markers,
    python_vm_output,
    run,
    scrub,
    sha256,
    clean_failure,
)
from pealang import __version__ as VERSION  # noqa: E402
from pealang.compiler import compile_source_to_bytecode  # noqa: E402
from pealang.native_backend import NATIVE_FORMAT  # noqa: E402
from pealang._r3b_collection_prototype import (  # noqa: E402
    _COLLECTION_OPS,
    _FORMAT,
    _c_source,
    _lower,
    _report,
)

NATIVE_STATUS = 'COLLECTION-PROTOTYPE'
SCOPE = ('private collection/index lowering prototype; public native path still '
         'falls back to the VM; not full R3b, not a public-index claim, not GA')


def build(source: Path, binary: Path, evidence: Path) -> dict:
    """Build and verify one private collection prototype artifact."""

    binary = binary.resolve()
    evidence = evidence.resolve()
    if binary.suffix == '' and os.name == 'nt':
        binary = binary.with_suffix('.exe')
    work = binary.parent
    work.mkdir(parents=True, exist_ok=True)
    evidence.parent.mkdir(parents=True, exist_ok=True)
    fields = {'format': _FORMAT, 'native_status': NATIVE_STATUS}

    if not source.is_file():
        return clean_failure(work, binary, evidence, 'source-file-missing',
                             source=display(source), **fields)
    source_text = source.read_text(encoding='utf-8')
    try:
        module = compile_source_to_bytecode(source_text)
    except Exception as exc:
        return clean_failure(
            work, binary, evidence, 'source-compile-failed',
            source=display(source), error=f'{type(exc).__name__}: {exc}', **fields)

    artifact = _lower(module)
    report = _report(module)
    if not artifact.supported:
        return clean_failure(
            work, binary, evidence, 'unsupported-collection-prototype',
            source=display(source), report=report, **fields)
    if report['status'] != 'PASS':
        return clean_failure(
            work, binary, evidence, 'python-prototype-parity-failed',
            source=display(source), report=report, **fields)
    if report['public_native_supported']:
        return clean_failure(
            work, binary, evidence, 'public-native-path-changed',
            source=display(source), report=report, **fields)

    compiler = compiler_version(work)
    if not compiler['available'] or compiler['version'] != ZIG_VERSION:
        return clean_failure(
            work, binary, evidence, 'compiler-unavailable-or-unpinned',
            source=display(source), compiler=compiler,
            expected_compiler_version=ZIG_VERSION, **fields)

    c_path = work / f'{binary.stem}.c'
    c_path.write_text(_c_source(artifact), encoding='utf-8')
    compile_command = run(
        [sys.executable, '-m', 'ziglang', 'cc', '-O2',
         '-o', str(binary), str(c_path)], ROOT, work)
    if compile_command['returncode'] != 0 or not binary.is_file():
        return clean_failure(
            work, binary, evidence, 'compiler-failed',
            source=display(source), c_source=display(c_path),
            command=compile_command, **fields)

    markers = python_markers(binary)
    if markers:
        return clean_failure(
            work, binary, evidence, 'python-runtime-markers',
            source=display(source), binary=display(binary),
            markers=markers, **fields)

    try:
        baseline = python_vm_output(source_text)
    except Exception as exc:
        return clean_failure(
            work, binary, evidence, 'baseline-failed',
            source=display(source), error=f'{type(exc).__name__}: {exc}', **fields)

    native_env = {'PATH': ''}
    if os.name == 'nt':
        native_env['SYSTEMROOT'] = os.environ.get('SYSTEMROOT', r'C:\Windows')
    with tempfile.TemporaryDirectory(prefix='pea-r3b-collections-') as scratch:
        executed = run([str(binary)], Path(scratch), work, env=native_env)
    executed['environment_policy'] = (
        'PATH emptied; SYSTEMROOT preserved on Windows only')
    native_output = executed['stdout'].splitlines()
    parity_ok = (executed['returncode'] == 0
                 and canonical_lines(native_output) == canonical_lines(baseline))
    if not parity_ok:
        return clean_failure(
            work, binary, evidence, 'native-parity-failed',
            source=display(source), binary=display(binary),
            command=executed, baseline_output=baseline,
            native_output=native_output, **fields)

    used_ops = sorted({item.op for item in artifact.instructions
                       if item.op in _COLLECTION_OPS})
    payload = {
        'format': _FORMAT,
        'version': VERSION,
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'PASS',
        'ga_status': 'NO-GO',
        'native_status': NATIVE_STATUS,
        'r3b_complete': False,
        'private_prototype': True,
        'scope': SCOPE,
        'policy': ('real compile and real execution only; private prototype; '
                   'no synthetic PASS, no approval, no GA claim'),
        'environment': {
            'platform': platform.platform(),
            'python_build_host': sys.version,
            'compiler': f'ziglang=={ZIG_VERSION}',
            'compiler_version': compiler['version'],
        },
        'native_execution_environment': {
            'PATH': '',
            'policy': 'PATH emptied; SYSTEMROOT preserved on Windows only',
        },
        'source': {'path': display(source), 'sha256': sha256(source)},
        'public_native': {
            'format': NATIVE_FORMAT,
            'supported_for_program': report['public_native_supported'],
            'public_runtime_mode': 'vm',
        },
        'prototype': {
            'artifact_digest': artifact.digest,
            'instructions': len(artifact.instructions),
            'collection_ops': used_ops,
            'python_parity': report['parity'],
        },
        'native': {
            'binary': display(binary),
            'sha256': sha256(binary),
            'c_source': display(c_path),
            'c_sha256': sha256(c_path),
        },
        'python_marker_scan': {
            'markers': [],
            'policy': ('byte scan for known CPython/PyInstaller markers; '
                       'not a full dependency or provenance audit'),
        },
        'native_parity': {
            'ok': True,
            'baseline_output': baseline,
            'native_output': native_output,
            'comparison': 'numeric strings canonicalized (2 == 2.0)',
        },
        'commands': {
            'compiler_version': compiler['command'],
            'compile': compile_command,
            'execute': executed,
        },
    }
    evidence.write_text(json.dumps(scrub(payload, work), indent=2,
                                   sort_keys=True) + '\n', encoding='utf-8')
    return {
        'status': 'PASS',
        'ga_status': 'NO-GO',
        'native_status': NATIVE_STATUS,
        'r3b_complete': False,
        'binary': display(binary),
        'evidence': display(evidence),
        'sha256': sha256(binary),
        'parity': True,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='build_native_collection_prototype')
    parser.add_argument('--source', default='examples/native/collections.pea')
    parser.add_argument('--output', default='build/native-r3b/collections')
    parser.add_argument('--evidence',
                        default='reports/native-r3b/collections-native.json')
    args = parser.parse_args(argv)

    source = (ROOT / args.source).resolve()
    binary = (ROOT / args.output).resolve()
    evidence = (ROOT / args.evidence).resolve()
    result = build(source, binary, evidence)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
