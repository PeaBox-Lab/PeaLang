"""Verify the private R3b-11 append/index composition prototype against the VM.

This phase produces no native binary. It runs the same bytecode on the standard
VM and on a private composition prototype, then writes evidence only when
output and result match. Evidence always says ``ga_status: NO-GO``,
``native_status: COMPOSE-PROTOTYPE``, and ``r3b_complete: false``.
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
from pealang._r3b_compose_prototype import _FORMAT, _report  # noqa: E402

NATIVE_STATUS = 'COMPOSE-PROTOTYPE'
SCOPE = ('private append/index composition prototype; no native binary, no '
         'filesystem resolution; public native path unchanged')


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


def verify(source: Path, evidence: Path) -> dict:
    """Run real VM/prototype parity and retain evidence only on PASS."""

    source = source.resolve()
    evidence = evidence.resolve()
    evidence.parent.mkdir(parents=True, exist_ok=True)
    if not source.is_file():
        return _failure(evidence, 'source-file-missing', source=display(source))

    try:
        source_text = source.read_text(encoding='utf-8')
        module = compile_source_to_bytecode(
            source_text, str(source.relative_to(ROOT)))
    except Exception as exc:
        return _failure(evidence, 'source-compile-failed',
                        source=display(source),
                        error=f'{type(exc).__name__}: {exc}')

    report = _report(module)
    if report['status'] != 'PASS':
        return _failure(evidence, 'prototype-parity-failed',
                        source=display(source), report=report)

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
        'policy': ('real VM and private prototype execution only; no native '
                   'binary, no filesystem resolution, no synthetic PASS, no '
                   'approval, no GA claim'),
        'source': {'path': display(source), 'sha256': sha256(source)},
        'public_native': {
            'format': report['public_native_format'],
            'supported_for_program': report['public_native_supported'],
            'public_runtime_mode': 'native',
        },
        'prototype': report,
        'commands': {
            'check': 'python scripts/verify_native_compose_prototype.py',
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
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='verify_native_compose_prototype')
    parser.add_argument('--source', default='examples/native/compose.pea')
    parser.add_argument('--evidence',
                        default='reports/native-r3b/compose-module.json')
    args = parser.parse_args(argv)
    result = verify(ROOT / args.source, ROOT / args.evidence)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
