"""Verify the private R3b-9 import/module prototype against the VM.

This phase produces no native binary and performs no filesystem module
resolution. It compiles the main and module sources, runs the standard VM with
the same in-memory loader, runs the private prototype, and writes evidence only
when output, result, and import cache use match. Evidence always says
``ga_status: NO-GO``, ``native_status: IMPORT-PROTOTYPE``, and
``r3b_complete: false``.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for candidate in (ROOT, SCRIPTS):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from build_native_binary import display, scrub, sha256  # noqa: E402
from pealang import __version__ as VERSION  # noqa: E402
from pealang.compiler import compile_source_to_bytecode  # noqa: E402
from pealang._r3b_import_prototype import _FORMAT, _report  # noqa: E402

NATIVE_STATUS = 'IMPORT-PROTOTYPE'
SCOPE = ('private import/module prototype with an in-memory loader; no native '
         'binary, no filesystem module resolution; public native path unchanged')


def _failure(evidence: Path, reason: str, **fields) -> dict:
    evidence.unlink(missing_ok=True)
    result = {
        'format': _FORMAT,
        'version': VERSION,
        'status': 'FAIL',
        'ga_status': 'NO-GO',
        'native_status': NATIVE_STATUS,
        'r3b_complete': False,
        'reason': reason,
    }
    result.update(fields)
    return result


def verify(source: Path, module_source: Path, evidence: Path) -> dict:
    """Run real VM/prototype parity and retain evidence only on PASS."""

    source = source.resolve()
    module_source = module_source.resolve()
    evidence = evidence.resolve()
    evidence.parent.mkdir(parents=True, exist_ok=True)
    if not source.is_file():
        return _failure(evidence, 'source-file-missing', source=display(source))
    if not module_source.is_file():
        return _failure(evidence, 'module-source-file-missing',
                        module_source=display(module_source))

    try:
        main = compile_source_to_bytecode(
            source.read_text(encoding='utf-8'), str(source.relative_to(ROOT)))
        child = compile_source_to_bytecode(
            module_source.read_text(encoding='utf-8'), module_source.name)
    except Exception as exc:
        return _failure(evidence, 'source-compile-failed',
                        error=f'{type(exc).__name__}: {exc}')

    modules = {module_source.name: child}
    report = _report(main, modules)
    if report['status'] != 'PASS':
        return _failure(evidence, 'prototype-parity-failed',
                        source=display(source),
                        module_source=display(module_source), report=report)

    payload = {
        'format': _FORMAT,
        'version': VERSION,
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'PASS',
        'ga_status': 'NO-GO',
        'native_status': NATIVE_STATUS,
        'r3b_complete': False,
        'private_prototype': True,
        'native_binary': None,
        'no_native_binary': True,
        'scope': SCOPE,
        'policy': ('real VM and private prototype execution with an in-memory '
                   'loader only; no native binary, no filesystem resolution, '
                   'no synthetic PASS, no approval, no GA claim'),
        'source': {'path': display(source), 'sha256': sha256(source)},
        'module_source': {
            'path': display(module_source), 'sha256': sha256(module_source),
            'binding_path': module_source.name,
        },
        'public_native': {
            'format': report['public_native_format'],
            'supported_for_program': report['public_native_supported'],
            'public_runtime_mode': 'native' if report['public_native_supported'] else 'vm',
        },
        'prototype': report,
        'commands': {
            'check': 'python scripts/verify_native_import_prototype.py',
        },
    }
    evidence.write_text(json.dumps(scrub(payload, source.parent), indent=2,
                                   sort_keys=True) + '\n', encoding='utf-8')
    return {
        'status': 'PASS',
        'ga_status': 'NO-GO',
        'native_status': NATIVE_STATUS,
        'r3b_complete': False,
        'evidence': display(evidence),
        'parity': True,
        'output': report['parity']['baseline']['output'],
        'module_loads': report['parity']['candidate']['module_loads'],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='verify_native_import_prototype')
    parser.add_argument('--source', default='examples/native/imports.pea')
    parser.add_argument('--module-source',
                        default='examples/native/imports_lib.pea')
    parser.add_argument('--evidence',
                        default='reports/native-r3b/imports-module.json')
    args = parser.parse_args(argv)
    result = verify(ROOT / args.source, ROOT / args.module_source,
                    ROOT / args.evidence)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
