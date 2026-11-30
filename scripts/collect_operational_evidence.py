"""Generate capability manifests from a spec of genuinely retained artifacts.

The spec only describes where real evidence lives. This script verifies that
each source file exists, hashes it, and writes the ``*.ci.json`` /
``*.attestation.json`` / ... manifests that the capability gates discover. It
never invents evidence, never writes a PASS record, and never marks a source
verified beyond "this exact file exists with this exact digest".
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pealang import __version__ as VERSION  # noqa: E402
from pealang.pre_v1_evidence_v0992 import REQUIRED  # noqa: E402

FORMAT = 'pealang-operational-evidence-index-v1'
NAME_RE = re.compile(r'^[a-z][a-z0-9_-]*$')
SKIP_DIRS = frozenset({'.git', '.venv', '__pycache__', '.pea_modules',
                       '.pea_test_index', 'build', 'node_modules', 'dist',
                       'reports'})

CAPABILITIES = {
    'ci': {
        'suffix': 'ci.json',
        'kinds': frozenset({
            'ci-run', 'platform-cell', 'commit-binding', 'pytest-report',
            'scanner-report', 'artifact-hash', 'cell-coverage', 'resource',
            'ci-demo',
        }),
    },
    'attestation': {
        'suffix': 'attestation.json',
        'kinds': frozenset({
            'wheel-digest', 'sdist-digest', 'container-manifest', 'sbom',
            'provenance', 'signature', 'reproducibility', 'resource',
            'artifact-demo',
        }),
    },
    'license': {
        'suffix': 'license.json',
        'kinds': frozenset({
            'license-inventory', 'license-policy', 'reviewer-decision',
            'approved-license', 'unknown-license', 'exception-record',
            'review-evidence', 'resource', 'license-demo',
        }),
    },
    'integration': {
        'suffix': 'integration.json',
        'kinds': frozenset({
            'database-connection', 'cloud-store', 'sharepoint-binding',
            'sftp-binding', 'redis-binding', 'redacted-endpoint',
            'fixture-result', 'resource', 'integration-demo',
        }),
    },
    'soak': {
        'suffix': 'soak.json',
        'kinds': frozenset({
            'security-review', 'threat-model', 'fuzz-corpus',
            'remediation-log', 'soak-run', 'load-profile', 'slo-adherence',
            'resource', 'soak-demo',
        }),
    },
    'support': {
        'suffix': 'support.json',
        'kinds': frozenset({
            'support-policy', 'incident-runbook', 'rollback-playbook',
            'owner-assignment', 'drill-evidence', 'sla-rto-target',
            'escalation-policy', 'resource', 'support-demo',
        }),
    },
    'declaration': {
        'suffix': 'declaration.json',
        'kinds': frozenset({
            'final-gate', 'pre-v1-evidence', 'maturity-report',
            'candidate-report', 'attestation-report', 'approval-signature',
            'ga-declaration', 'resource', 'ga-demo',
        }),
    },
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(65536), b''):
            digest.update(block)
    return digest.hexdigest()


def source_path(source: str):
    """Resolve a repo-relative source, rejecting traversal and skipped dirs."""
    candidate = Path(source)
    if candidate.is_absolute() or '..' in candidate.parts:
        return None
    if any(part in SKIP_DIRS for part in candidate.parts[:-1]):
        return None
    resolved = (ROOT / candidate).resolve()
    if not resolved.is_relative_to(ROOT):
        return None
    return resolved


def validate_spec(spec: dict) -> list[str]:
    errors = []
    if not isinstance(spec, dict) or spec.get('format') != FORMAT:
        return ['spec must be an operational evidence index template']
    if spec.get('version') != VERSION:
        errors.append(f"spec version {spec.get('version')!r} != {VERSION}")
    entries = spec.get('entries')
    if not isinstance(entries, list) or not entries:
        return errors + ['spec entries must be a non-empty list']
    seen = set()
    for number, entry in enumerate(entries):
        label = f'entries[{number}]'
        if not isinstance(entry, dict):
            errors.append(f'{label} must be an object')
            continue
        name = entry.get('name')
        capability = entry.get('capability')
        kind = entry.get('kind')
        source = entry.get('source')
        requires = entry.get('requires', [])
        bindings = entry.get('bindings', [])
        if not isinstance(name, str) or not NAME_RE.match(name):
            errors.append(f'{label}.name is invalid')
        elif name in seen:
            errors.append(f'{label}.name duplicates {name}')
        else:
            seen.add(name)
        if capability not in CAPABILITIES:
            errors.append(f'{label}.capability is invalid')
        elif kind not in CAPABILITIES[capability]['kinds']:
            errors.append(f'{label}.kind is invalid for {capability}')
        if not isinstance(source, str) or source_path(source) is None:
            errors.append(f'{label}.source is not a safe repo-relative path')
        for field, value in (('requires', requires), ('bindings', bindings)):
            if not isinstance(value, list) or not all(
                    isinstance(item, str) and item for item in value):
                errors.append(f'{label}.{field} must be a list of strings')
        for binding in bindings if isinstance(bindings, list) else []:
            if binding not in REQUIRED:
                errors.append(f'{label} binds unknown evidence {binding!r}')
    return errors


def collect(spec: dict, outdir: Path, allow_missing: bool = False) -> dict:
    errors = validate_spec(spec)
    if errors:
        raise ValueError('; '.join(errors))

    outdir.mkdir(parents=True, exist_ok=True)
    expected = {(entry.get('capability'), entry.get('name'))
                for entry in spec['entries'] if isinstance(entry, dict)}
    for capability, rules in CAPABILITIES.items():
        directory = outdir / capability
        if not directory.is_dir():
            continue
        suffix = '.' + rules['suffix']
        for stale in directory.glob('*' + suffix):
            if (capability, stale.name[:-len(suffix)]) not in expected:
                stale.unlink()

    entries = []
    gaps = []
    written = []
    for spec_entry in spec['entries']:
        source = spec_entry['source']
        resolved = source_path(source)
        if not resolved.is_file():
            if allow_missing:
                gaps.append({'name': spec_entry['name'],
                             'source': source, 'reason': 'source file missing'})
                stale = outdir / spec_entry['capability'] / (
                    f"{spec_entry['name']}.{CAPABILITIES[spec_entry['capability']]['suffix']}")
                stale.unlink(missing_ok=True)
                continue
            raise ValueError(f"missing evidence source: {source}")

        capability = spec_entry['capability']
        directory = outdir / capability
        directory.mkdir(parents=True, exist_ok=True)
        suffix = CAPABILITIES[capability]['suffix']
        manifest_path = directory / f"{spec_entry['name']}.{suffix}"
        manifest = {
            'name': spec_entry['name'],
            'version': spec['version'],
            'kind': spec_entry['kind'],
            'evidence': [source],
            'requires': sorted(set(spec_entry.get('requires', []))),
            'bindings': sorted(set(spec_entry.get('bindings', []))),
        }
        manifest_path.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + '\n',
            encoding='utf-8')
        written.append(manifest_path.relative_to(ROOT).as_posix())
        entries.append({
            'name': spec_entry['name'],
            'capability': capability,
            'kind': spec_entry['kind'],
            'source': source,
            'sha256': sha256(resolved),
            'size': resolved.stat().st_size,
            'bindings': manifest['bindings'],
            'requires': manifest['requires'],
            'manifest': manifest_path.relative_to(ROOT).as_posix(),
        })

    bound = {}
    for entry in entries:
        for name in entry['bindings']:
            bound.setdefault(name, []).append(entry['name'])
    missing = sorted(set(REQUIRED) - set(bound))
    index = {
        'format': FORMAT,
        'version': VERSION,
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'policy': ('integrity facts only; no PASS claim and no external '
                   'verification is implied'),
        'required': list(REQUIRED),
        'bound': bound,
        'missing': missing,
        'entries': entries,
        'gaps': gaps,
    }
    index_path = outdir / 'EVIDENCE_INDEX.json'
    index_path.write_text(json.dumps(index, indent=2, sort_keys=True) + '\n',
                          encoding='utf-8')
    return {
        'index': index_path.relative_to(ROOT).as_posix() if index_path.is_relative_to(ROOT) else str(index_path),
        'manifests': written,
        'missing': missing,
        'gaps': gaps,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='collect_operational_evidence')
    parser.add_argument('--spec', required=True)
    parser.add_argument('--outdir', default='release-evidence/1.0/collected')
    parser.add_argument('--allow-missing', action='store_true')
    parser.add_argument('--require-complete', action='store_true')
    args = parser.parse_args(argv)

    spec_path = Path(args.spec).resolve()
    try:
        spec = json.loads(spec_path.read_text(encoding='utf-8'))
        result = collect(spec, (ROOT / args.outdir).resolve(),
                         allow_missing=args.allow_missing)
    except (OSError, ValueError) as exc:
        print(f'evidence collection failed: {exc}', file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, sort_keys=True))
    if args.require_complete and (result['missing'] or result['gaps']):
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
