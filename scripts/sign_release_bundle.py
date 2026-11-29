"""Sign an already-built release bundle with an external Ed25519 key.

The private key is never copied into the bundle. The public key is recorded in
SIGNING.json so a verifier can reproduce the check with the exact key used.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from build_release_bundle import (  # noqa: E402
    VERSION, artifact_hashes, sign_bundle, write_json,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='sign_release_bundle')
    parser.add_argument('bundle', help='release bundle directory')
    parser.add_argument('--private-key', required=True)
    parser.add_argument('--public-key')
    parser.add_argument('--publisher')
    args = parser.parse_args(argv)

    outdir = Path(args.bundle).resolve()
    summary_path = outdir / 'RELEASE_BUNDLE.json'
    summary = json.loads(summary_path.read_text(encoding='utf-8'))
    if summary.get('format') != 'pealang-release-bundle-v1':
        raise SystemExit(f'not a PeaLang release bundle: {summary_path}')
    if summary.get('version') != VERSION:
        raise SystemExit('bundle version does not match this checkout')

    artifacts = artifact_hashes(outdir)
    if artifacts != summary.get('artifacts'):
        raise SystemExit('bundle artifacts changed since the reproducible build')

    signing = sign_bundle(outdir, artifacts, args.private_key,
                          args.public_key, args.publisher)
    write_json(outdir / 'SIGNING.json', signing)
    summary['status'] = signing['status']
    summary['signatures'] = [item['signature'] for item in signing['artifacts']]
    write_json(summary_path, summary)
    print(json.dumps({'status': signing['status'],
                      'verified': signing['verified']}, sort_keys=True))
    return 0 if signing['verified'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
