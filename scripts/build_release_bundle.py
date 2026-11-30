"""Build a reproducible, honestly signed PeaLang release bundle.

The bundle contains:
  - wheel and sdist, normalized for byte-for-byte reproducibility
  - SHA256SUMS.txt
  - SBOM.json (CycloneDX 1.4 compatible)
  - provenance.json
  - SIGNING.json (UNSIGNED unless a real key is supplied and verified)
  - RELEASE_BUNDLE.json summary

Usage:
    python scripts/build_release_bundle.py
    python scripts/build_release_bundle.py --private-key key.key --public-key key.pub
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

try:  # Python 3.10 compatibility
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - exercised by older runtimes
    import tomli as tomllib  # type: ignore[no-redef]

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pealang import __version__ as VERSION  # noqa: E402

DEFAULT_EPOCH = '1700000000'  # 2023-11-14, safely after ZIP's 1980 minimum
WHEEL_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
GENERATED_PARTS = {
    '.git', '.pytest_cache', '.pea_test_index', '.venv', '__pycache__',
    'build', 'dist', 'extension-lifecycle', 'marketplace-storage',
    'node_modules', 'reports',
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(65536), b''):
            digest.update(block)
    return digest.hexdigest()


def _build_env() -> dict[str, str]:
    env = os.environ.copy()
    env['SOURCE_DATE_EPOCH'] = os.environ.get('SOURCE_DATE_EPOCH', DEFAULT_EPOCH)
    env['PYTHONHASHSEED'] = '0'
    env['TZ'] = 'UTC'
    return env


def normalize_wheel(path: Path) -> None:
    """Rewrite a wheel with sorted entries and fixed ZIP timestamps."""
    with zipfile.ZipFile(path, 'r') as source:
        entries = [(info, source.read(info.filename)) for info in source.infolist()]
    temporary = path.with_name(path.name + '.tmp')
    with zipfile.ZipFile(temporary, 'w', compression=zipfile.ZIP_DEFLATED) as target:
        for info, data in sorted(entries, key=lambda item: item[0].filename):
            normalized = zipfile.ZipInfo(info.filename, date_time=WHEEL_TIMESTAMP)
            normalized.compress_type = zipfile.ZIP_DEFLATED
            normalized.external_attr = info.external_attr
            normalized.create_system = info.create_system
            target.writestr(normalized, data)
    temporary.replace(path)


def normalize_sdist(path: Path) -> None:
    """Rewrite an sdist with sorted members and fixed tar/gzip metadata."""
    entries: list[tuple[str, bytes, str, str]] = []
    with tarfile.open(path, 'r:gz') as source:
        for member in source.getmembers():
            data = source.extractfile(member).read() if member.isfile() else b''
            kind = (tarfile.DIRTYPE if member.isdir()
                    else tarfile.SYMTYPE if member.issym()
                    else tarfile.REGTYPE)
            entries.append((member.name, data, kind, member.linkname))

    temporary = path.with_name(path.name + '.tmp')
    with open(temporary, 'wb') as raw:
        with gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode='w',
                              format=tarfile.PAX_FORMAT) as target:
                for name, data, kind, linkname in sorted(entries,
                                                         key=lambda item: item[0]):
                    info = tarfile.TarInfo(name)
                    info.type = kind
                    info.mtime = 0
                    info.uid = info.gid = 0
                    info.uname = info.gname = ''
                    info.mode = 0o755 if kind == tarfile.DIRTYPE else 0o644
                    info.linkname = linkname
                    info.size = len(data)
                    target.addfile(info, io.BytesIO(data) if data else None)
    temporary.replace(path)


def normalize_artifacts(directory: Path) -> None:
    for path in sorted(directory.iterdir()):
        if path.is_file() and path.name.endswith('.whl'):
            normalize_wheel(path)
        elif path.is_file() and path.name.endswith('.tar.gz'):
            normalize_sdist(path)


def artifact_hashes(directory: Path) -> dict[str, str]:
    names = []
    for path in directory.iterdir():
        if path.is_file() and (path.name.endswith('.whl') or
                               path.name.endswith('.tar.gz')):
            names.append(path.name)
    return {name: sha256(directory / name) for name in sorted(names)}


def build_release(outdir: Path, runs: int = 2) -> dict:
    """Build twice, prove byte-identical output, and copy one verified set."""
    if runs < 2:
        raise ValueError('reproducible build check requires at least two runs')
    try:
        relative = outdir.relative_to(ROOT)
    except ValueError as exc:
        raise ValueError('outdir must be inside the repository') from exc
    if len(relative.parts) < 2:
        raise ValueError('outdir must be at least two levels below the repository root')

    if outdir.exists():
        shutil.rmtree(outdir)
    outdir.mkdir(parents=True)

    maps: list[dict[str, str]] = []
    with tempfile.TemporaryDirectory() as temporary:
        first_source: Path | None = None
        for index in range(runs):
            target = Path(temporary) / f'build-{index}'
            target.mkdir()
            subprocess.run([sys.executable, '-m', 'build', '--outdir', str(target)],
                           cwd=str(ROOT), env=_build_env(), check=True)
            normalize_artifacts(target)
            maps.append(artifact_hashes(target))
            if first_source is None:
                first_source = target
        if any(item != maps[0] for item in maps[1:]):
            raise RuntimeError(f'reproducible build check failed: {maps}')
        for name in maps[0]:
            shutil.copy2(first_source / name, outdir / name)
    return {
        'ok': True,
        'runs': runs,
        'algorithm': 'sha256',
        'hashes': maps[0],
    }


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + '\n',
                    encoding='utf-8')


def write_sha256sums(outdir: Path, artifacts: dict[str, str]) -> None:
    lines = [f'{digest}  {name}\n' for name, digest in sorted(artifacts.items())]
    (outdir / 'SHA256SUMS.txt').write_text(''.join(lines), encoding='utf-8')


def canonical_name(name: str) -> str:
    return re.sub(r'[-_.]+', '-', name).lower()


def declared_dependencies() -> list[str]:
    """Read deterministic dependency declarations instead of installed extras."""
    data = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
    project = data.get('project', {})
    requirements: list[str] = []
    for raw in project.get('dependencies') or []:
        requirements.extend(part.strip() for part in raw.split(',') if part.strip())
    for group in (project.get('optional-dependencies') or {}).values():
        for raw in group or []:
            requirements.extend(part.strip() for part in raw.split(',') if part.strip())
    return sorted(set(requirements))


def build_sbom(artifacts: dict[str, str]) -> dict:
    components = []
    seen: set[str] = set()
    for requirement in declared_dependencies():
        raw_name = re.split(r'[<>=!~;[\s]', requirement, 1)[0].strip()
        if not raw_name:
            continue
        name = canonical_name(raw_name)
        if name in seen:
            continue
        seen.add(name)
        purl = f'pkg:pypi/{name}'
        components.append({
            'type': 'library',
            'bom-ref': purl,
            'name': name,
            'purl': purl,
            'properties': [{'name': 'declaredRequirement', 'value': requirement}],
        })
    for name, digest in sorted(artifacts.items()):
        components.append({
            'type': 'file',
            'bom-ref': f'file:{name}',
            'name': name,
            'hashes': [{'alg': 'SHA-256', 'content': digest}],
        })
    return {
        'bomFormat': 'CycloneDX',
        'specVersion': '1.4',
        'version': 1,
        'metadata': {
            'component': {
                'type': 'application',
                'bom-ref': f'pkg:pypi/pealang@{VERSION}',
                'name': 'pealang',
                'version': VERSION,
            },
            'tools': [{
                'vendor': 'PeaLang',
                'name': 'build_release_bundle',
                'version': VERSION,
            }],
            'properties': [{
                'name': 'dependencySource',
                'value': 'pyproject.toml declared requirements',
            }],
        },
        'components': sorted(components, key=lambda item: item['bom-ref']),
    }


def git_head() -> str:
    try:
        result = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=str(ROOT),
                                capture_output=True, text=True, check=True)
        return result.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ''


def git_clean() -> bool:
    """Report whether tracked sources are clean, ignoring build-generated egg-info."""
    try:
        result = subprocess.run(['git', 'status', '--porcelain',
                                 '--untracked-files=no'], cwd=str(ROOT),
                                capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return False
    lines = [line for line in result.stdout.splitlines()
             if 'pealang.egg-info/' not in line]
    return not lines


def source_manifest(root: Path = ROOT) -> list[dict]:
    """Deterministic inventory of source files; generated artifacts are excluded."""
    root = Path(root)
    rows = []
    for path in sorted(root.rglob('*')):
        relative = path.relative_to(root)
        parts = relative.parts
        if not path.is_file() or path.name.endswith(('.pyc', '.pyo')):
            continue
        if any(part in GENERATED_PARTS or part.endswith('.egg-info')
               for part in parts[:-1]):
            continue
        if relative.name.startswith('.pea_'):
            continue
        rows.append({
            'path': relative.as_posix(),
            'size': path.stat().st_size,
            'sha256': sha256(path),
        })
    return rows


def build_provenance(artifacts: dict[str, str], reproducible: dict,
                     environment: dict) -> dict:
    rows = source_manifest()
    canonical = json.dumps(rows, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return {
        'format': 'pealang-release-provenance-v1',
        'subjects': [
            {'name': name, 'sha256': digest}
            for name, digest in sorted(artifacts.items())
        ],
        'builder': {
            'name': 'build_release_bundle',
            'version': VERSION,
            'python': platform.python_version(),
            'platform': platform.system(),
        },
        'source': {
            'commit': git_head(),
            'clean': git_clean(),
            'file_count': len(rows),
            'canonical_manifest_sha256': hashlib.sha256(canonical).hexdigest(),
        },
        'environment': environment,
        'reproducible': reproducible,
        'normalization': {
            'wheel': 'sorted ZIP entries; fixed 1980-01-01 timestamps',
            'sdist': 'sorted tar members; fixed mtime/uid/gid; gzip mtime=0',
        },
    }


def sign_bundle(outdir: Path, artifacts: dict[str, str], private_key: str | None,
                public_key: str | None, publisher: str | None) -> dict:
    if not private_key:
        return {
            'signed': False,
            'verified': False,
            'status': 'UNSIGNED',
            'reason': 'no private key supplied; no signature is claimed',
            'artifacts': [],
        }
    from pealang.ed25519_signing import sign_ed25519, verify_ed25519
    from pealang.errors import PeaError

    public_path = public_key or (str(private_key) + '.pub')
    public_key_text = None
    if Path(public_path).is_file():
        public_key_text = Path(public_path).read_text(encoding='utf-8').strip()
    results = []
    for name, digest in sorted(artifacts.items()):
        package = outdir / name
        signature, envelope = sign_ed25519(
            str(package), private_key, output=str(outdir / (name + '.sig')),
            publisher=publisher)
        verified = False
        verification_error = None
        if public_key_text:
            try:
                verified = verify_ed25519(str(package), str(signature), public_path)
            except PeaError as exc:
                verification_error = str(exc)
        results.append({
            'artifact': name,
            'sha256': digest,
            'signature': Path(signature).name,
            'key_id': envelope.key_id,
            'verified': verified,
            'verification_error': verification_error,
        })
    verified = bool(public_key_text) and all(item['verified'] for item in results)
    status = 'SIGNED_VERIFIED' if verified else 'SIGNED_UNVERIFIED'
    reason = None
    if not public_key_text:
        reason = 'no public key supplied; signatures were created but not verified'
    elif not verified:
        reason = 'one or more signatures failed verification'
    return {
        'signed': True,
        'verified': verified,
        'status': status,
        'reason': reason,
        'publisher': publisher,
        'public_key': public_key_text,
        'artifacts': results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='build_release_bundle')
    parser.add_argument('--outdir', default=str(ROOT / 'dist' / 'release'))
    parser.add_argument('--runs', type=int, default=2)
    parser.add_argument('--private-key')
    parser.add_argument('--public-key')
    parser.add_argument('--publisher')
    args = parser.parse_args(argv)

    outdir = Path(args.outdir).resolve()
    reproducible = build_release(outdir, runs=args.runs)
    artifacts = artifact_hashes(outdir)
    write_sha256sums(outdir, artifacts)

    environment = {
        'source_date_epoch': _build_env()['SOURCE_DATE_EPOCH'],
        'python_hash_seed': '0',
        'timezone': 'UTC',
    }
    write_json(outdir / 'SBOM.json', build_sbom(artifacts))
    write_json(outdir / 'provenance.json',
               build_provenance(artifacts, reproducible, environment))
    signing = sign_bundle(outdir, artifacts, args.private_key,
                          args.public_key, args.publisher)
    write_json(outdir / 'SIGNING.json', signing)
    summary = {
        'format': 'pealang-release-bundle-v1',
        'version': VERSION,
        'status': signing['status'],
        'ga_status': 'NO-GO',
        'artifacts': artifacts,
        'files': ['SHA256SUMS.txt', 'SBOM.json', 'provenance.json',
                  'SIGNING.json'],
        'signatures': [item['signature'] for item in signing['artifacts']],
        'reproducible': reproducible['ok'],
    }
    write_json(outdir / 'RELEASE_BUNDLE.json', summary)
    print(outdir / 'RELEASE_BUNDLE.json')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
