import importlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
MANIFEST = json.loads(
    (ROOT / 'RELEASE_MANIFEST.json').read_text(encoding='utf-8'))
VERSION = MANIFEST['version']
PREVIOUS_VERSION = MANIFEST['previous_version']

STRICT_COMMANDS = (
    'devex-v2', 'finance-pack', 'data-pack', 'web-pack', 'android-pack',
    'ios-pack', 'game-pack', 'embedded-pack', 'cloud-pack',
    'ecosystem-pack', 'certified-pack', 'observability-pack', 'slo-pack',
    'chaos-pack', 'capacity-pack', 'release-governance', 'agent-safety',
    'serving-conformance', 'pilot-evidence', 'mobile-delivery',
    'game-delivery', 'embedded-delivery', 'maturity-gate',
    'release-candidate', 'ci-evidence', 'artifact-attestation',
    'license-review', 'live-integration', 'security-soak',
    'support-operations', 'stable-declaration',
)


def test_strict_validators_fail_on_zero_discovery(tmp_path):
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


def test_historical_module_invocations_fail_closed():
    for module in ('pealang.final_release_gate_v099',
                   'pealang.pre_v1_evidence_v0992'):
        result = subprocess.run(
            [sys.executable, '-m', module], capture_output=True, text=True,
            cwd=str(ROOT))
        output = result.stdout + result.stderr
        assert result.returncode != 0, module
        assert 'NO-GO' in output, (module, output)


def test_ga_handoff_is_current_strict_and_fail_closed():
    handoff = (ROOT / 'docs/GA_EVIDENCE_HANDOFF.md').read_text(encoding='utf-8')
    assert VERSION in handoff
    assert '--fail-on-incomplete' in handoff
    assert 'NO-GO' in handoff
    assert 'synthetic' in handoff.lower()
    for command in ('final_release_gate_v099', 'pre_v1_evidence_v0992'):
        assert command in handoff
    checklist = (ROOT / 'release-evidence/1.0/HANDOFF_CHECKLIST.md').read_text(
        encoding='utf-8')
    assert VERSION in checklist and 'NO-GO' in checklist
    template = json.loads(
        (ROOT / 'release-evidence/1.0/EVIDENCE_TEMPLATE.json').read_text(
            encoding='utf-8'))
    assert template['status'].startswith('NO-GO')
    assert template['current_release'] == VERSION
    assert template['target'] == '1.0.0'


def test_performance_gate_uses_pinned_baseline_job():
    text = (ROOT / '.github/workflows/performance-gate.yml').read_text(
        encoding='utf-8')
    assert text.count('--save-baseline') == 1
    assert 'perf-baseline' in text
    assert f'v{PREVIOUS_VERSION}' in text
    assert 'Download pinned performance baseline' in text
    assert '--baseline baseline.json' in text
    assert 'perf_report.json' in text


def test_matrix_and_scanner_workflows_are_pinned():
    nodes = (ROOT / '.github/workflows/java-node-matrix.yml').read_text(
        encoding='utf-8')
    assert 'npm ci' in nodes and 'npm install' not in nodes
    assert 'browser-report.txt' in nodes
    assert 'Upload browser report' in nodes
    scanners = (ROOT / '.github/workflows/security-scanners.yml').read_text(
        encoding='utf-8')
    assert '@master' not in scanners
    for pin in ('pip-audit==', 'bandit==', 'semgrep==', 'detect-secrets=='):
        assert pin in scanners
    assert 'aquasecurity/trivy-action@' in scanners


def test_historical_capability_pins_are_unchanged():
    module = importlib.import_module('test_ga_evidence_handoff_v322')
    for _, function_name, pinned in module.GATES:
        assert pinned in (
            '5.14.0', '5.15.0', '5.16.0', '5.17.0', '5.18.0', '5.19.0',
            '5.20.0')
