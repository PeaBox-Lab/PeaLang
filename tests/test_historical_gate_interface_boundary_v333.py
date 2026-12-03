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
PHASE = 138

FROZEN_DIGEST = ('2e9f93e8506331d00131a33c3b99d799c3893d5f3ea1680acd3d245'
                 '8327d461d')

GATE_MODULES = (
    'pealang.ci_evidence',
    'pealang.artifact_attestation',
    'pealang.license_review',
    'pealang.live_integration',
    'pealang.security_soak',
    'pealang.support_operations',
    'pealang.stable_declaration',
    'pealang.final_release_gate_v099',
    'pealang.pre_v1_evidence_v0992',
)
CLI_VALIDATORS = (
    'ci-evidence', 'artifact-attestation', 'license-review',
    'live-integration', 'security-soak', 'support-operations',
    'stable-declaration',
)
CAPABILITY_PINS = {
    'CI_EVIDENCE_VERSION': '5.14.0',
    'ARTIFACT_ATTESTATION_VERSION': '5.15.0',
    'LICENSE_REVIEW_VERSION': '5.16.0',
    'LIVE_INTEGRATION_VERSION': '5.17.0',
    'SECURITY_SOAK_VERSION': '5.18.0',
    'SUPPORT_OPERATIONS_VERSION': '5.19.0',
    'STABLE_DECLARATION_VERSION': '5.20.0',
}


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
    for name, module in (
        ('CI_EVIDENCE_VERSION', 'pealang.ci_evidence'),
        ('ARTIFACT_ATTESTATION_VERSION', 'pealang.artifact_attestation'),
        ('LICENSE_REVIEW_VERSION', 'pealang.license_review'),
        ('LIVE_INTEGRATION_VERSION', 'pealang.live_integration'),
        ('SECURITY_SOAK_VERSION', 'pealang.security_soak'),
        ('SUPPORT_OPERATIONS_VERSION', 'pealang.support_operations'),
        ('STABLE_DECLARATION_VERSION', 'pealang.stable_declaration'),
    ):
        assert getattr(importlib.import_module(module), name) == CAPABILITY_PINS[name]


def test_historical_gates_are_not_cli_commands():
    result = subprocess.run([sys.executable, '-m', 'pealang.cli', 'info'],
                            capture_output=True, text=True, cwd=str(ROOT))
    payload = json.loads(result.stdout)
    commands = set(payload['commands'])
    for module in GATE_MODULES:
        assert module not in commands, module
    for command in CLI_VALIDATORS:
        assert command in commands, command

    help_text = (ROOT / 'pealang/help_spec.json').read_text(encoding='utf-8')
    overview = json.loads(help_text)['overview']
    for module in GATE_MODULES:
        assert module not in help_text, module
        assert module not in overview, module
    for command in CLI_VALIDATORS:
        assert command in overview, command


def test_direct_module_invocations_stay_fail_closed():
    for module in GATE_MODULES:
        result = subprocess.run([sys.executable, '-m', module],
                                capture_output=True, text=True, cwd=str(ROOT))
        assert result.returncode != 0, (module, result.stdout, result.stderr)
        payload = json.loads(result.stdout.strip())
        assert payload['decision'] == 'NO-GO', module
        assert payload['gate'] == 'FAIL', module
        assert payload['approvals'] == [], module


def test_baseline_and_evidence_boundary_track_active_release():
    perf = (ROOT / '.github/workflows/performance-gate.yml').read_text(
        encoding='utf-8')
    assert f'ref: v{PREVIOUS_VERSION}' in perf
    assert f'ref: v{VERSION}' not in perf
    assert perf.count('--save-baseline') == 1
    assert '--baseline baseline.json' in perf
    assert 'perf_report.json' in perf
    handoff = (ROOT / 'docs/GA_EVIDENCE_HANDOFF.md').read_text(encoding='utf-8')
    assert f'Current release: {VERSION}. Phase {PHASE} maintains' in handoff
    assert f'`v{PREVIOUS_VERSION}` `perf-baseline` job' in handoff
    assert 'not registered as CLI' in handoff
    assert 'Do not add a CLI alias' in handoff
    assert 'NO-GO' in handoff and 'synthetic PASS' in handoff
    template = json.loads(
        (ROOT / 'release-evidence/1.0/EVIDENCE_TEMPLATE.json').read_text(
            encoding='utf-8'))
    assert template['status'].startswith('NO-GO')
    assert template['current_release'] == VERSION
    assert template['validator_policy'].startswith('strict')
    checklist = (ROOT / 'release-evidence/1.0/HANDOFF_CHECKLIST.md').read_text(
        encoding='utf-8')
    assert VERSION in checklist and 'NO-GO' in checklist
    spec65 = (ROOT / 'spec/65-ga-evidence-handoff.md').read_text(
        encoding='utf-8')
    assert f'Maintained at {VERSION} by Phase {PHASE}.' in spec65


def test_prior_contract_checks_track_active_release():
    needle = (
        f"assert f'Current release: {{VERSION}}. Phase {PHASE} maintains' "
        'in handoff')
    for rel in ('tests/test_capability_gate_invocation_v331.py',
                'tests/test_fail_closed_gate_output_v332.py'):
        assert needle in (ROOT / rel).read_text(encoding='utf-8'), rel
    integrity = (ROOT / 'tests/test_release_integrity_boundary_v329.py').read_text(
        encoding='utf-8')
    assert "MANIFEST['previous_version']" in integrity
