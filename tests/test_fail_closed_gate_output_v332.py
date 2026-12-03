import importlib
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

CAPABILITY_GATES = {
    'pealang.ci_evidence': ('CI_EVIDENCE_VERSION', '5.14.0'),
    'pealang.artifact_attestation': ('ARTIFACT_ATTESTATION_VERSION', '5.15.0'),
    'pealang.license_review': ('LICENSE_REVIEW_VERSION', '5.16.0'),
    'pealang.live_integration': ('LIVE_INTEGRATION_VERSION', '5.17.0'),
    'pealang.security_soak': ('SECURITY_SOAK_VERSION', '5.18.0'),
    'pealang.support_operations': ('SUPPORT_OPERATIONS_VERSION', '5.19.0'),
    'pealang.stable_declaration': ('STABLE_DECLARATION_VERSION', '5.20.0'),
}
HISTORICAL_GATES = {
    'pealang.final_release_gate_v099': (None, '0.99.0-rc1'),
    'pealang.pre_v1_evidence_v0992': (None, '0.99.2'),
}
ALL_GATES = {**CAPABILITY_GATES, **HISTORICAL_GATES}
COMMON_KEYS = {'version', 'target', 'decision', 'gate', 'reason', 'approvals'}
STRICT_COMMANDS = ('devex-v2', 'ci-evidence', 'stable-declaration')


def test_release_metadata_and_frozen_core_are_unchanged():
    assert MANIFEST['version'] == VERSION == SPEC_VERSION
    assert MANIFEST['previous_version'] == PREVIOUS_VERSION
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
    assert len(api['added']) == 94
    wheels = sorted((ROOT / 'dist').glob('pealang-*-py3-none-any.whl'))
    sdists = sorted((ROOT / 'dist').glob('pealang-*.tar.gz'))
    assert [item.name for item in wheels] == [
        f'pealang-{VERSION}-py3-none-any.whl']
    assert [item.name for item in sdists] == [f'pealang-{VERSION}.tar.gz']


def test_capability_version_pins_are_unchanged():
    for name, (constant, pinned) in CAPABILITY_GATES.items():
        module = importlib.import_module(name)
        assert getattr(module, constant) == pinned, name


def test_fail_closed_invocations_share_a_common_contract():
    for name, (_, expected_version) in ALL_GATES.items():
        result = subprocess.run([sys.executable, '-m', name],
                                capture_output=True, text=True, cwd=str(ROOT))
        assert result.returncode != 0, (name, result.stdout, result.stderr)
        payload = json.loads(result.stdout.strip())
        assert COMMON_KEYS <= set(payload), (name, payload)
        assert payload['version'] == expected_version, name
        assert payload['target'] == '1.0.0', name
        assert payload['decision'] == 'NO-GO', name
        assert payload['gate'] == 'FAIL', name
        assert payload['reason'], name
        assert payload['approvals'] == [], name
        assert set(payload) - COMMON_KEYS <= {'required'}, (name, payload)


def test_strict_cli_gates_fail_closed_on_zero_discovery(tmp_path):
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


def test_baseline_and_evidence_boundary_track_active_release():
    perf = (ROOT / '.github/workflows/performance-gate.yml').read_text(
        encoding='utf-8')
    assert f'ref: v{PREVIOUS_VERSION}' in perf
    assert f'ref: v{VERSION}' not in perf
    assert perf.count('--save-baseline') == 1
    assert '--baseline baseline.json' in perf
    assert 'perf_report.json' in perf
    handoff = (ROOT / 'docs/GA_EVIDENCE_HANDOFF.md').read_text(encoding='utf-8')
    assert f'Current release: {VERSION}. Phase 141 maintains' in handoff
    assert f'`v{PREVIOUS_VERSION}` `perf-baseline` job' in handoff
    assert 'common fail-closed JSON contract' in handoff
    assert 'empty `approvals` list' in handoff
    for name in ALL_GATES:
        assert f'python -m {name}' in handoff
    assert 'NO-GO' in handoff and 'synthetic PASS' in handoff
    template = json.loads(
        (ROOT / 'release-evidence/1.0/EVIDENCE_TEMPLATE.json').read_text(
            encoding='utf-8'))
    assert template['status'].startswith('NO-GO')
    assert template['current_release'] == VERSION
    assert template['target'] == '1.0.0'
    assert template['validator_policy'].startswith('strict')
    checklist = (ROOT / 'release-evidence/1.0/HANDOFF_CHECKLIST.md').read_text(
        encoding='utf-8')
    assert VERSION in checklist and 'NO-GO' in checklist
    spec65 = (ROOT / 'spec/65-ga-evidence-handoff.md').read_text(
        encoding='utf-8')
    assert f'Maintained at {VERSION} by Phase 141.' in spec65


def test_prior_invocation_check_tracks_active_release():
    previous = (ROOT / 'tests/test_capability_gate_invocation_v331.py').read_text(
        encoding='utf-8')
    assert "assert f'Current release: {VERSION}. Phase 141 maintains' in handoff" in previous
    hygiene = (ROOT / 'tests/test_version_residual_hygiene_v330.py').read_text(
        encoding='utf-8')
    assert "MANIFEST['previous_version']" in hygiene
