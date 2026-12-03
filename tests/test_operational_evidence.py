import hashlib
import json
import sys
from pathlib import Path

import pytest

import pealang
from pealang.pre_v1_evidence_v0992 import REQUIRED

ROOT = Path(__file__).parents[1]
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import check_operational_evidence as checker  # noqa: E402
import collect_operational_evidence as collector  # noqa: E402
import verify_install_scenarios as scenarios  # noqa: E402


def evidence_entry(name, capability, kind, source, bindings=None, requires=None):
    return {
        'name': name,
        'capability': capability,
        'kind': kind,
        'source': source,
        'requires': requires or [],
        'bindings': bindings or [],
    }


def spec_with(*entries):
    return {
        'format': collector.FORMAT,
        'version': pealang.__version__,
        'entries': list(entries),
    }


def test_collector_hashes_real_sources_and_records_gaps(tmp_path, monkeypatch):
    monkeypatch.setattr(collector, 'ROOT', tmp_path)
    source = tmp_path / 'evidence' / 'pytest.xml'
    source.parent.mkdir(parents=True)
    source.write_bytes(b'<testsuite tests="1" />\n')
    spec = spec_with(evidence_entry(
        'full-regression-ci', 'ci', 'ci-run',
        'evidence/pytest.xml', bindings=['full-regression']))

    result = collector.collect(spec, tmp_path / 'collected')
    assert result['gaps'] == []
    assert 'full-regression' not in result['missing']
    index = json.loads((tmp_path / 'collected' / 'EVIDENCE_INDEX.json').read_text(
        encoding='utf-8'))
    assert index['entries'][0]['sha256'] == hashlib.sha256(
        source.read_bytes()).hexdigest()
    manifest = json.loads((tmp_path / 'collected' / 'ci'
                           / 'full-regression-ci.ci.json').read_text(encoding='utf-8'))
    assert manifest['evidence'] == ['evidence/pytest.xml']
    assert manifest['version'] == pealang.__version__

    missing = spec_with(evidence_entry(
        'bandit', 'ci', 'scanner-report', 'evidence/absent.json',
        bindings=['bandit']))
    with pytest.raises(ValueError, match='missing evidence source'):
        collector.collect(missing, tmp_path / 'collected')
    gaps = collector.collect(missing, tmp_path / 'collected', allow_missing=True)
    assert gaps['gaps'][0]['name'] == 'bandit'
    assert not (tmp_path / 'collected' / 'ci' / 'bandit.ci.json').exists()


def test_collector_rejects_unsafe_sources_and_unknown_bindings():
    unsafe = spec_with(evidence_entry(
        'bad', 'ci', 'ci-run', '../outside.json', bindings=['bandit']))
    errors = collector.validate_spec(unsafe)
    assert any('safe repo-relative' in item for item in errors)

    unknown = spec_with(evidence_entry(
        'bad', 'ci', 'ci-run', 'evidence/run.json', bindings=['not-real']))
    assert any('unknown evidence' in item for item in collector.validate_spec(unknown))


def test_strict_check_fails_closed_with_empty_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(checker, 'ROOT', tmp_path)
    outdir = tmp_path / 'collected'
    result = checker.check(tmp_path, outdir, tmp_path / 'absent-index.json', {},
                           write_state=True)
    assert result['decision'] == 'NO-GO'
    assert result['ga_status'] == 'NO-GO'
    assert all(item['gate'] == 'FAIL' for item in result['checks'])
    assert all(item['baseline_established'] is False for item in result['checks'])
    assert result['evidence']['missing'] == sorted(REQUIRED)
    assert (outdir / 'GA_DECISION.json').is_file()

    args = ['--root', str(tmp_path), '--outdir', str(outdir),
            '--index', str(tmp_path / 'absent-index.json'), '--strict']
    assert checker.main(args) == 1


def test_scenario_evidence_is_written_only_after_real_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(scenarios, 'ROOT', tmp_path)
    report = {
        'created_utc': '2026-01-01T00:00:00+00:00',
        'environment': {'platform': 'test'},
        'artifacts': {'current': {'name': 'pealang-5.44.0-py3-none-any.whl',
                                  'sha256': 'a' * 64}},
    }
    evidence_dir = tmp_path / 'install'
    passing = {'status': 'PASS', 'commands': {'version': {'returncode': 0}}}
    written = scenarios.write_scenario_evidence(
        evidence_dir, 'offline', passing, report, tmp_path / 'work')
    assert written == 'install/offline-install.json'
    payload = json.loads((evidence_dir / 'offline-install.json').read_text(
        encoding='utf-8'))
    assert payload['status'] == 'PASS'
    assert payload['ga_status'] == 'NO-GO'
    assert payload['policy'] == 'real command output only; no synthetic PASS record'

    blocked = {'status': 'BLOCKED', 'reason': 'no genuine earlier wheel'}
    assert scenarios.write_scenario_evidence(
        evidence_dir, 'offline', blocked, report, tmp_path / 'work') is None
    assert not (evidence_dir / 'offline-install.json').exists()


def test_ga_dossier_template_contains_no_approval_or_pass_claim():
    dossier = json.loads((ROOT / 'release-evidence/1.0'
                          / 'GA_DOSSIER.template.json').read_text(encoding='utf-8'))
    assert dossier['format'] == 'pealang-ga-dossier-v1'
    assert 'approvals' not in dossier
    assert set(dossier['approval_requirements']) == {
        'release-owner', 'security-owner', 'operations-owner'}
    sections = [dossier['audit_closure'], dossier['final_gate']]
    sections.extend(dossier['final_sections'].values())
    assert all(section['passed'] is False for section in sections)


def test_evidence_workflow_is_dispatch_only_and_never_publishes():
    workflow = (ROOT / '.github/workflows/operational-evidence.yml').read_text(
        encoding='utf-8')
    for marker in (
        'workflow_dispatch',
        'ci_run_id',
        'run-id: ${{ inputs.ci_run_id }}',
        'collect_operational_evidence.py',
        'check_operational_evidence.py',
        '--strict',
        'continue-on-error: true',
        'verify_install_scenarios.py',
        'upload-artifact@v4',
    ):
        assert marker in workflow, marker
    for forbidden in ('twine upload', 'gh release create', 'publish: true',
                      'aquasecurity/trivy-action@master'):
        assert forbidden not in workflow
