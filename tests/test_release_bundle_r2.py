import io
import json
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

import pealang

ROOT = Path(__file__).parents[1]
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import build_release_bundle as builder  # noqa: E402
import verify_release_bundle as verifier  # noqa: E402

VERSION = pealang.__version__
ARTIFACT_NAMES = (f'pealang-{VERSION}-py3-none-any.whl',
                  f'pealang-{VERSION}.tar.gz')


def make_bundle(directory: Path) -> dict[str, str]:
    directory.mkdir(parents=True, exist_ok=True)
    for name in ARTIFACT_NAMES:
        (directory / name).write_bytes(f'{name}: real fixture bytes\n'.encode())
    hashes = builder.artifact_hashes(directory)
    builder.write_sha256sums(directory, hashes)
    builder.write_json(directory / 'SBOM.json', builder.build_sbom(hashes))
    builder.write_json(directory / 'provenance.json', {
        'format': 'pealang-release-provenance-v1',
        'subjects': [{'name': name, 'sha256': digest}
                     for name, digest in sorted(hashes.items())],
        'reproducible': {'ok': True, 'hashes': hashes},
    })
    return hashes


def write_records(directory: Path, hashes: dict[str, str], signing: dict) -> None:
    builder.write_json(directory / 'SIGNING.json', signing)
    builder.write_json(directory / 'RELEASE_BUNDLE.json', {
        'format': 'pealang-release-bundle-v1',
        'version': VERSION,
        'status': signing['status'],
        'ga_status': 'NO-GO',
        'artifacts': hashes,
        'files': ['SHA256SUMS.txt', 'SBOM.json', 'provenance.json',
                  'SIGNING.json'],
        'signatures': [item['signature'] for item in signing['artifacts']],
        'reproducible': True,
    })


def test_builder_uses_declared_dependencies_and_clean_source_inventory(tmp_path):
    source = builder.build_sbom({'artifact.whl': 'a' * 64})
    assert source['bomFormat'] == 'CycloneDX'
    assert source['specVersion'] == '1.4'
    libraries = {item['name'] for item in source['components']
                 if item['type'] == 'library'}
    assert 'cryptography' in libraries
    assert 'fastapi' in libraries
    assert 'pydantic' in libraries
    assert 'pip' not in libraries
    assert 'fa' not in libraries
    files = [item for item in source['components'] if item['type'] == 'file']
    assert files[0]['hashes'][0]['content'] == 'a' * 64

    root = tmp_path / 'source'
    root.mkdir()
    (root / 'src.py').write_text('x = 1\n', encoding='utf-8')
    for generated in ('dist', 'build', '__pycache__', '.git'):
        path = root / generated
        path.mkdir(parents=True)
        (path / 'noise.txt').write_text('noise', encoding='utf-8')
    rows = builder.source_manifest(root)
    assert [row['path'] for row in rows] == ['src.py']


def test_normalization_is_byte_identical_for_reordered_archives(tmp_path):
    first = tmp_path / 'first.whl'
    second = tmp_path / 'second.whl'
    with zipfile.ZipFile(first, 'w') as archive:
        archive.writestr('b.txt', 'B')
        archive.writestr('a.txt', 'A')
    with zipfile.ZipFile(second, 'w') as archive:
        archive.writestr(zipfile.ZipInfo('a.txt', (2030, 5, 6, 7, 8, 10)), 'A')
        archive.writestr(zipfile.ZipInfo('b.txt', (2030, 5, 6, 7, 8, 10)), 'B')
    builder.normalize_wheel(first)
    builder.normalize_wheel(second)
    assert first.read_bytes() == second.read_bytes()

    first_tar = tmp_path / 'first.tar.gz'
    second_tar = tmp_path / 'second.tar.gz'
    for path, entries in ((first_tar, [('b.txt', b'B'), ('a.txt', b'A')]),
                          (second_tar, [('a.txt', b'A'), ('b.txt', b'B')])):
        with tarfile.open(path, 'w:gz') as archive:
            for name, data in entries:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                info.mtime = 1700000000
                archive.addfile(info, io.BytesIO(data))
    builder.normalize_sdist(first_tar)
    builder.normalize_sdist(second_tar)
    assert first_tar.read_bytes() == second_tar.read_bytes()


def test_build_release_rejects_weak_and_outside_targets(tmp_path):
    with pytest.raises(ValueError, match='at least two runs'):
        builder.build_release(ROOT / 'dist' / 'r2-invalid', runs=1)
    with pytest.raises(ValueError, match='inside the repository'):
        builder.build_release(tmp_path / 'outside', runs=2)


def test_unsigned_bundle_verifies_but_cannot_satisfy_signature_guard(tmp_path):
    directory = tmp_path / 'bundle'
    hashes = make_bundle(directory)
    signing = builder.sign_bundle(directory, hashes, None, None, None)
    write_records(directory, hashes, signing)

    report = verifier.verify(directory)
    assert report['ok'] is True, report['checks']
    assert verifier.verify(directory, require_signature=True)['ok'] is False

    (directory / ARTIFACT_NAMES[0]).write_bytes(b'tampered')
    assert verifier.verify(directory)['ok'] is False


def test_ed25519_round_trip_and_wrong_key_rejection(tmp_path):
    from pealang.ed25519_signing import generate_ed25519_keypair

    directory = tmp_path / 'bundle'
    hashes = make_bundle(directory)
    _, private, public = generate_ed25519_keypair(tmp_path / 'release.key')
    signing = builder.sign_bundle(directory, hashes, str(private),
                                  str(public), 'r2-test')
    assert signing['status'] == 'SIGNED_VERIFIED'
    write_records(directory, hashes, signing)
    assert verifier.verify(directory, require_signature=True)['ok'] is True

    generate_ed25519_keypair(tmp_path / 'wrong.key')
    assert verifier.verify(directory, require_signature=True,
                           public_key=str(tmp_path / 'wrong.key.pub'))['ok'] is False


def test_sign_script_reports_unverified_without_public_key(tmp_path):
    from pealang.ed25519_signing import generate_ed25519_keypair

    directory = tmp_path / 'bundle'
    hashes = make_bundle(directory)
    write_records(directory, hashes, builder.sign_bundle(
        directory, hashes, None, None, None))
    _, private, public = generate_ed25519_keypair(tmp_path / 'release.key')
    public.unlink()
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / 'sign_release_bundle.py'), str(directory),
         '--private-key', str(private)],
        capture_output=True, text=True, cwd=str(ROOT))
    assert result.returncode == 1, (result.stdout, result.stderr)
    signed = json.loads((directory / 'SIGNING.json').read_text(encoding='utf-8'))
    assert signed['status'] == 'SIGNED_UNVERIFIED'
    assert signed['verified'] is False


def test_workflow_publishes_only_after_real_guards(tmp_path):
    workflow = (ROOT / '.github/workflows/release-publish.yml').read_text(
        encoding='utf-8')
    for marker in (
        'workflow_dispatch',
        'inputs.publish',
        'environment: release',
        'Require real release secrets and tag',
        'PYPI_API_TOKEN',
        'GH_TOKEN',
        'PEA_SIGNING_PRIVATE_KEY_B64',
        'PEA_SIGNING_PUBLIC_KEY_B64',
        'sign_release_bundle.py',
        'verify_release_bundle.py dist/release --require-signature',
        'twine upload dist/release/*.whl dist/release/*.tar.gz',
        'gh release create',
        'aquasecurity/trivy-action@master',
    ):
        if marker.startswith('aquasecurity'):
            assert marker not in workflow
        else:
            assert marker in workflow, marker


def test_roadmap_and_guide_state_honest_r2_status():
    roadmap = (ROOT / 'docs/ONE_LANGUAGE_ROADMAP.md').read_text(encoding='utf-8')
    assert 'R2 - Published, signed distribution (pipeline prepared; not published)' in roadmap
    assert 'ga_status' not in roadmap or 'NO-GO' in roadmap
    assert 'R3b - Native standalone runtime (core unfreeze decision required)' in roadmap

    guide = (ROOT / 'docs/RELEASE_BUNDLE.md').read_text(encoding='utf-8')
    for marker in (
        'python scripts/build_release_bundle.py --outdir dist/release-r2',
        'python scripts/verify_release_bundle.py dist/release-r2',
        'SIGNED_UNVERIFIED',
        'UNSIGNED',
        'ga_status: NO-GO',
        'No registry artifacts',
        'GA remains `NO-GO`',
    ):
        assert marker in guide, marker


def test_release_metadata_still_unchanged():
    manifest = json.loads(
        (ROOT / 'RELEASE_MANIFEST.json').read_text(encoding='utf-8'))
    assert manifest['version'] == VERSION
    assert manifest['status'] == 'PASS'
    assert manifest['pytest_tests_passed'] == 436
    assert manifest['conformance_cases_passed'] == 500
    assert manifest['fuzz_iterations'] == 250
    assert manifest['tests_failed'] == 0
