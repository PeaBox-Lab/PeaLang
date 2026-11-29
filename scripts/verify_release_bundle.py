"""Verify a PeaLang release bundle without trusting its own summary.

Checks artifact hashes, checksum file, SBOM subjects, provenance subjects,
signing records, and -- when required -- real Ed25519 signatures.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from build_release_bundle import VERSION, artifact_hashes  # noqa: E402


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8'))


def parse_checksums(path: Path) -> dict[str, str]:
    rows = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        digest, separator, name = line.partition('  ')
        if not separator:
            raise ValueError(f'malformed checksum line: {line!r}')
        rows[name] = digest
    return rows


def verify(outdir: Path, require_signature: bool = False,
           public_key: str | None = None) -> dict:
    outdir = Path(outdir).resolve()
    checks: dict[str, bool] = {}
    names = ('RELEASE_BUNDLE.json', 'SHA256SUMS.txt', 'SBOM.json',
             'provenance.json', 'SIGNING.json')
    for name in names:
        checks[f'file:{name}'] = (outdir / name).is_file()
    if not all(checks.values()):
        return {'ok': False, 'checks': checks, 'artifacts': {}, 'signatures': []}

    summary = read_json(outdir / 'RELEASE_BUNDLE.json')
    signing = read_json(outdir / 'SIGNING.json')
    sbom = read_json(outdir / 'SBOM.json')
    provenance = read_json(outdir / 'provenance.json')
    expected = summary.get('artifacts') or {}
    actual = artifact_hashes(outdir)

    checks['summary:format'] = summary.get('format') == 'pealang-release-bundle-v1'
    checks['summary:version'] = summary.get('version') == VERSION
    checks['summary:reproducible'] = summary.get('reproducible') is True
    checks['summary:no_synthetic_go'] = summary.get('ga_status') == 'NO-GO'
    checks['artifacts:set'] = set(actual) == set(expected)
    checks['artifacts:hashes'] = actual == expected
    checks['artifacts:checksums'] = parse_checksums(outdir / 'SHA256SUMS.txt') == expected

    sbom_files = {
        item['name']: item['hashes'][0]['content']
        for item in sbom.get('components', [])
        if item.get('type') == 'file' and item.get('hashes')
    }
    checks['sbom:format'] = (sbom.get('bomFormat') == 'CycloneDX' and
                             sbom.get('specVersion') == '1.4')
    checks['sbom:subjects'] = sbom_files == expected

    provenance_subjects = {
        item['name']: item['sha256']
        for item in provenance.get('subjects', [])
    }
    checks['provenance:format'] = str(
        provenance.get('format', '')).startswith('pealang-release-provenance-')
    checks['provenance:subjects'] = provenance_subjects == expected
    checks['provenance:reproducible_hashes'] = (
        (provenance.get('reproducible') or {}).get('hashes') == expected)

    signed_rows = signing.get('artifacts') or []
    checks['signing:record'] = (
        isinstance(signing.get('signed'), bool) and
        isinstance(signing.get('verified'), bool))
    if signing.get('signed'):
        checks['signing:subjects'] = (
            {row['artifact']: row['sha256'] for row in signed_rows} == expected)
        checks['signing:files'] = all(
            (outdir / row['signature']).is_file() for row in signed_rows)
    else:
        checks['signing:unsigned'] = (
            signing.get('status') == 'UNSIGNED' and
            signing.get('verified') is False and not signed_rows)

    signature_rows: list[dict] = []
    if require_signature:
        from pealang.ed25519_signing import verify_ed25519
        from pealang.errors import PeaError

        key_file = public_key
        temporary: tempfile.TemporaryDirectory | None = None
        if key_file is None:
            embedded = signing.get('public_key')
            checks['signature:public_key'] = bool(embedded)
            if embedded:
                temporary = tempfile.TemporaryDirectory()
                key_file = str(Path(temporary.name) / 'release.pub')
                Path(key_file).write_text(embedded + '\n', encoding='utf-8')
        else:
            checks['signature:public_key'] = Path(key_file).is_file()

        checks['signature:status'] = signing.get('status') == 'SIGNED_VERIFIED'
        checks['signature:all_verified'] = (
            bool(signed_rows) and all(row.get('verified') is True
                                      for row in signed_rows))
        if key_file and Path(key_file).is_file() and checks['signing:subjects']:
            for row in signed_rows:
                name = row['artifact']
                checked = False
                try:
                    checked = verify_ed25519(str(outdir / name),
                                             str(outdir / row['signature']),
                                             key_file)
                except (OSError, ValueError, KeyError, TypeError, PeaError):
                    checked = False
                signature_rows.append({
                    'artifact': name,
                    'verified': bool(checked),
                })
            checks['signature:cryptographic'] = all(
                row['verified'] for row in signature_rows) and bool(signature_rows)
        else:
            checks['signature:cryptographic'] = False
        if temporary is not None:
            temporary.cleanup()

    return {
        'ok': all(checks.values()),
        'checks': checks,
        'artifacts': expected,
        'signatures': signature_rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='verify_release_bundle')
    parser.add_argument('bundle', help='release bundle directory')
    parser.add_argument('--require-signature', action='store_true')
    parser.add_argument('--public-key', help='trusted public key override')
    args = parser.parse_args(argv)
    report = verify(Path(args.bundle), require_signature=args.require_signature,
                    public_key=args.public_key)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
