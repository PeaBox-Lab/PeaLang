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

FROZEN_DIGEST = ('2e9f93e8506331d00131a33c3b99d799c3893d5f3ea1680acd3d245'
                 '8327d461d')

PINNED_VERSIONS = {
    'RELEASE_GOVERNANCE_VERSION': '5.5.0',
    'CAPACITY_PACK_VERSION': '5.4.0',
    'CHAOS_PACK_VERSION': '5.3.0',
    'SLO_PACK_VERSION': '5.2.0',
    'OBSERVABILITY_PACK_VERSION': '5.1.0',
    'CERTIFIED_PACK_VERSION': '5.0.0',
    'ECOSYSTEM_PACK_VERSION': '3.1.62',
    'CLOUD_PACK_VERSION': '3.1.61',
    'EMBEDDED_PACK_VERSION': '3.1.60',
    'GAME_PACK_VERSION': '3.1.59',
    'IOS_PACK_VERSION': '3.1.58',
    'ANDROID_PACK_VERSION': '3.1.57',
    'WEB_PACK_VERSION': '3.1.56',
    'DATA_PACK_VERSION': '3.1.55',
    'FINANCE_PACK_VERSION': '3.1.54',
    'AGENT_SAFETY_VERSION': '5.6.0',
    'SERVING_CONFORMANCE_VERSION': '5.7.0',
    'PILOT_EVIDENCE_VERSION': '5.8.0',
    'MOBILE_DELIVERY_VERSION': '5.9.0',
    'GAME_DELIVERY_VERSION': '5.10.0',
    'EMBEDDED_DELIVERY_VERSION': '5.11.0',
    'MATURITY_GATE_VERSION': '5.12.0',
    'RELEASE_CANDIDATE_VERSION': '5.13.0',
    'CI_EVIDENCE_VERSION': '5.14.0',
    'ARTIFACT_ATTESTATION_VERSION': '5.15.0',
    'LICENSE_REVIEW_VERSION': '5.16.0',
    'LIVE_INTEGRATION_VERSION': '5.17.0',
    'SECURITY_SOAK_VERSION': '5.18.0',
    'SUPPORT_OPERATIONS_VERSION': '5.19.0',
    'STABLE_DECLARATION_VERSION': '5.20.0',
}

STRICT_COMMANDS = ('devex-v2', 'ci-evidence', 'stable-declaration')


def test_release_integrity_invariants_are_unchanged():
    assert MANIFEST['version'] == VERSION == SPEC_VERSION
    assert MANIFEST['release_line'] == f'tagged release v{VERSION}'
    for key, expected in (('pytest_tests_passed', 436),
                          ('conformance_cases_passed', 500),
                          ('fuzz_iterations', 250),
                          ('tests_failed', 0),
                          ('status', 'PASS')):
        assert MANIFEST.get(key) == expected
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


def test_pinned_component_versions_are_unchanged():
    for name, expected in PINNED_VERSIONS.items():
        assert getattr(pealang, name) == expected, name
    assert pealang.CERTIFIED_PACK_VERSION == '5.0.0'


def test_current_packaging_metadata_is_aligned():
    pyproject = (ROOT / 'pyproject.toml').read_text(encoding='utf-8')
    assert f'version="{VERSION}"' in pyproject
    container = (ROOT / 'Containerfile').read_text(encoding='utf-8')
    assert f'COPY dist/pealang-{VERSION}-py3-none-any.whl' in container
    assert f'image.version="{VERSION}"' in container
    package_info = (ROOT / 'pealang.egg-info/PKG-INFO').read_text(
        encoding='utf-8')
    assert f'Version: {VERSION}' in package_info
    assert 'Version: 0.99.6' not in package_info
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
    assert [path.name for path in (ROOT / 'dist').glob(
        'pealang-*-py3-none-any.whl')] == [
            f'pealang-{VERSION}-py3-none-any.whl']
    assert [path.name for path in (ROOT / 'dist').glob(
        'pealang-*.tar.gz')] == [f'pealang-{VERSION}.tar.gz']


def test_performance_baseline_tracks_previous_tagged_release():
    text = (ROOT / '.github/workflows/performance-gate.yml').read_text(
        encoding='utf-8')
    assert f"ref: v{MANIFEST['previous_version']}" in text
    assert text.count('--save-baseline') == 1
    assert '--baseline baseline.json' in text
    assert 'perf_report.json' in text
    handoff = (ROOT / 'docs/GA_EVIDENCE_HANDOFF.md').read_text(
        encoding='utf-8')
    assert f"`v{MANIFEST['previous_version']}` `perf-baseline` job" in handoff


def test_ga_evidence_boundary_stays_no_go():
    template_path = ROOT / 'release-evidence/1.0/EVIDENCE_TEMPLATE.json'
    template = json.loads(template_path.read_text(encoding='utf-8'))
    assert template['status'].startswith('NO-GO')
    assert template['current_release'] == VERSION
    assert template['target'] == '1.0.0'
    assert template['validator_policy'].startswith('strict')
    for path in (ROOT / 'release-evidence').rglob('*.json'):
        data = json.loads(path.read_text(encoding='utf-8'))
        assert data.get('decision') != 'GO', path
        assert data.get('approvals') in (None, [], {}), path
        assert data.get('status', '').startswith('NO-GO') or path != template_path
    handoff = (ROOT / 'docs/GA_EVIDENCE_HANDOFF.md').read_text(encoding='utf-8')
    checklist = (ROOT / 'release-evidence/1.0/HANDOFF_CHECKLIST.md').read_text(
        encoding='utf-8')
    assert VERSION in handoff and 'NO-GO' in handoff
    assert VERSION in checklist and 'NO-GO' in checklist
    assert 'synthetic PASS records' in handoff


def test_strict_gates_and_historical_modules_fail_closed(tmp_path):
    empty = tmp_path / 'empty'
    empty.mkdir()
    for command in STRICT_COMMANDS:
        result = subprocess.run(
            [sys.executable, '-m', 'pealang.cli', command, str(empty),
             '--check', '--fail-on-incomplete'],
            capture_output=True, text=True, cwd=str(ROOT))
        output = result.stdout + result.stderr
        assert result.returncode != 0, command
        assert 'FAIL' in output or 'no-evidence' in output, (command, output)
    for module in ('pealang.final_release_gate_v099',
                   'pealang.pre_v1_evidence_v0992'):
        result = subprocess.run([sys.executable, '-m', module],
                                capture_output=True, text=True, cwd=str(ROOT))
        assert result.returncode != 0, module
        assert 'NO-GO' in result.stdout + result.stderr, module
