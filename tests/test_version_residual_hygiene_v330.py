import json
import subprocess
import sys
from pathlib import Path

import pealang
from pealang.core_freeze import (
    PublicAPIGate, public_api_snapshot, verify_core_freeze, _symbol_names,
)
from pealang.specification import SECTIONS, SPEC_VERSION

ROOT = Path(__file__).parents[1]
MANIFEST = json.loads(
    (ROOT / 'RELEASE_MANIFEST.json').read_text(encoding='utf-8'))
VERSION = pealang.__version__
PREVIOUS_VERSION = MANIFEST['previous_version']

FROZEN_DIGEST = ('2e9f93e8506331d00131a33c3b99d799c3893d5f3ea1680acd3d245'
                 '8327d461d')

ACTIVE_SURFACE = (
    'pyproject.toml',
    'pealang/__init__.py',
    'pealang/specification.py',
    'pealang/conformance_suite.py',
    'pealang/audit_closure_v0991.py',
    'pealang/registry_auth.py',
    'pealang/runtime_service.py',
    'Containerfile',
    'examples/hello.pea',
    'browser-sdk/README.md',
    'browser-sdk/package.json',
    'typescript-sdk/package.json',
    'typescript-sdk/package-lock.json',
    'react-sdk/package.json',
    'react-sdk/package-lock.json',
    'java-sdk/pom.xml',
    'rust-sdk/Cargo.toml',
    'docs/REACT_SDK.md',
    'docs/WEB_SDK.md',
    'docs/TYPESCRIPT_REACT.md',
    'help/REACT_SDK.md',
    'help/WEB_SDK.md',
    'spec/00-introduction.md',
)


def test_manifest_current_and_previous_fields_are_exact():
    assert PREVIOUS_VERSION != VERSION
    assert MANIFEST['version'] == VERSION == SPEC_VERSION
    assert MANIFEST['release_line'] == f'tagged release v{VERSION}'
    assert MANIFEST['previous_version'] == PREVIOUS_VERSION
    for key, expected in (('pytest_tests_passed', 436),
                          ('conformance_cases_passed', 500),
                          ('fuzz_iterations', 250),
                          ('tests_failed', 0),
                          ('status', 'PASS')):
        assert MANIFEST.get(key) == expected


def test_active_release_surface_has_no_stale_current_version():
    for rel in ACTIVE_SURFACE:
        text = (ROOT / rel).read_text(encoding='utf-8')
        assert VERSION in text, rel
        assert PREVIOUS_VERSION not in text, rel


def test_packaging_and_artifacts_track_only_current_release():
    for rel in ('typescript-sdk/package.json', 'browser-sdk/package.json',
                'react-sdk/package.json'):
        assert json.loads((ROOT / rel).read_text(encoding='utf-8'))[
            'version'] == VERSION
    react = json.loads((ROOT / 'react-sdk/package.json').read_text(
        encoding='utf-8'))
    assert react['peerDependencies']['@pealang/client'] == VERSION
    for rel in ('typescript-sdk/package-lock.json',
                'react-sdk/package-lock.json'):
        lock = json.loads((ROOT / rel).read_text(encoding='utf-8'))
        assert lock['packages']['']['version'] == VERSION
    assert f'<version>{VERSION}</version>' in (
        ROOT / 'java-sdk/pom.xml').read_text(encoding='utf-8')
    assert f'version = "{VERSION}"' in (
        ROOT / 'rust-sdk/Cargo.toml').read_text(encoding='utf-8')
    assert f'COPY dist/pealang-{VERSION}-py3-none-any.whl' in (
        ROOT / 'Containerfile').read_text(encoding='utf-8')
    assert (ROOT / f'dist/pealang-{VERSION}-py3-none-any.whl').is_file()
    assert [path.name for path in (ROOT / 'dist').glob(
        'pealang-*-py3-none-any.whl')] == [
            f'pealang-{VERSION}-py3-none-any.whl']
    assert [path.name for path in (ROOT / 'dist').glob(
        'pealang-*.tar.gz')] == [f'pealang-{VERSION}.tar.gz']


def test_performance_baseline_is_the_previous_tagged_release():
    text = (ROOT / '.github/workflows/performance-gate.yml').read_text(
        encoding='utf-8')
    assert f'ref: v{PREVIOUS_VERSION}' in text
    assert text.count('--save-baseline') == 1
    assert 'perf-baseline' in text
    assert '--baseline baseline.json' in text
    assert 'perf_report.json' in text
    handoff = (ROOT / 'docs/GA_EVIDENCE_HANDOFF.md').read_text(
        encoding='utf-8')
    assert f'Current release: {VERSION}.' in handoff
    assert f'`v{PREVIOUS_VERSION}` `perf-baseline` job' in handoff
    assert 'NO-GO' in handoff


def test_frozen_core_and_api_snapshot_are_unchanged():
    assert len(SECTIONS) == 13
    freeze = verify_core_freeze()
    assert freeze['gate'] == 'PASS'
    assert freeze['digest'] == FROZEN_DIGEST
    baseline = json.loads(
        (ROOT / 'PUBLIC_API_SNAPSHOT.json').read_text(encoding='utf-8'))
    current = public_api_snapshot(ROOT / 'pealang')
    api = PublicAPIGate().compare(_symbol_names(baseline),
                                  _symbol_names(current))
    assert api['gate'] == 'PASS'
    assert not api['removed']
    assert len(api['added']) == 92


def test_evidence_boundary_stays_no_go():
    template_path = ROOT / 'release-evidence/1.0/EVIDENCE_TEMPLATE.json'
    template = json.loads(template_path.read_text(encoding='utf-8'))
    assert template['status'].startswith('NO-GO')
    assert template['current_release'] == VERSION
    assert template['target'] == '1.0.0'
    for path in (ROOT / 'release-evidence').rglob('*.json'):
        data = json.loads(path.read_text(encoding='utf-8'))
        assert data.get('decision') != 'GO', path
        assert data.get('approvals') in (None, [], {}), path
    checklist = (ROOT / 'release-evidence/1.0/HANDOFF_CHECKLIST.md').read_text(
        encoding='utf-8')
    assert VERSION in checklist and 'NO-GO' in checklist
    for module in ('pealang.final_release_gate_v099',
                   'pealang.pre_v1_evidence_v0992'):
        result = subprocess.run([sys.executable, '-m', module],
                                capture_output=True, text=True, cwd=str(ROOT))
        assert result.returncode != 0, module
        assert 'NO-GO' in result.stdout + result.stderr, module
