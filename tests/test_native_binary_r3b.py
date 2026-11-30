import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

from pealang.core_freeze import core_freeze_report

ROOT = Path(__file__).parents[1]
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import build_native_binary as builder  # noqa: E402

FROZEN_DIGEST = ('2e9f93e8506331d00131a33c3b99d799c3893d5f3ea1680acd3d2458327d461d')
ZIG_AVAILABLE = importlib.util.find_spec('ziglang') is not None


@pytest.mark.skipif(not ZIG_AVAILABLE, reason='install ziglang==0.13.0 to build native binaries')
def test_subset_native_binary_is_real_and_honest(tmp_path):
    source = ROOT / 'examples/native/loop.pea'
    binary = tmp_path / 'native' / ('loop.exe' if os.name == 'nt' else 'loop')
    evidence = tmp_path / 'reports' / 'loop-native.json'

    result = builder.build(source, binary, evidence)
    assert result['status'] == 'PASS'
    assert result['ga_status'] == 'NO-GO'
    assert result['native_status'] == 'SUBSET-NATIVE'
    assert result['r3b_complete'] is False
    assert binary.is_file() and evidence.is_file()

    payload = json.loads(evidence.read_text(encoding='utf-8'))
    assert payload['status'] == 'PASS'
    assert payload['ga_status'] == 'NO-GO'
    assert payload['native_status'] == 'SUBSET-NATIVE'
    assert payload['r3b_complete'] is False
    assert payload['environment']['compiler'] == 'ziglang==0.13.0'
    assert payload['environment']['compiler_version'] == '0.13.0'
    assert payload['python_marker_scan']['markers'] == []
    assert payload['native_execution_environment']['PATH'] == ''
    assert payload['commands']['execute']['environment_policy'].startswith('PATH emptied')
    assert payload['parity']['ok'] is True
    assert payload['parity']['baseline_output'] == ['0', '1', '2']
    assert payload['parity']['native_output'] == ['0', '1', '2']
    assert payload['native']['sha256'] == builder.sha256(binary)
    assert 'approvals' not in payload and 'decision' not in payload


@pytest.mark.skipif(not ZIG_AVAILABLE, reason='install ziglang==0.13.0 to build native binaries')
def test_unsupported_program_fails_closed_without_evidence(tmp_path):
    source = tmp_path / 'unsupported.pea'
    source.write_text('function f(a) { return a + 1 }\nprint f(3)\n',
                      encoding='utf-8')
    binary = tmp_path / 'native' / (
        'unsupported.exe' if os.name == 'nt' else 'unsupported')
    evidence = tmp_path / 'reports' / 'unsupported.json'
    binary.parent.mkdir(parents=True)
    evidence.parent.mkdir(parents=True)
    binary.write_bytes(b'stale')
    evidence.write_text('{"status": "PASS"}', encoding='utf-8')

    result = builder.build(source, binary, evidence)
    assert result['status'] == 'FAIL'
    assert result['reason'] == 'unsupported-native-subset'
    assert result['ga_status'] == 'NO-GO'
    assert not binary.exists()
    assert not evidence.exists()


def test_python_marker_scan_rejects_embedded_cpython(tmp_path):
    binary = tmp_path / 'fake.exe'
    binary.write_bytes(b'bootstrap\0libpython\0')
    assert builder.python_markers(binary) == ['libpython']


def test_unfreeze_decision_and_r3b_limits_are_documented():
    roadmap = (ROOT / 'docs/ONE_LANGUAGE_ROADMAP.md').read_text(encoding='utf-8')
    assert 'R3b - Native standalone runtime (core unfreeze decision required)' in roadmap
    assert 'Core unfreeze decision: granted by the user on 2026-11-30' in roadmap
    assert 'R3b-1 - Native subset executable' in roadmap
    assert 'R3b is not complete' in roadmap
    assert 'NO-GO' in roadmap

    guide = (ROOT / 'docs/NATIVE_R3B.md').read_text(encoding='utf-8')
    for marker in (
        'ziglang==0.13.0',
        'python scripts/build_native_binary.py',
        'SUBSET-NATIVE',
        'r3b_complete: false',
        'native_execution_environment.PATH',
        'not a full R3b runtime',
        'GA remains `NO-GO`',
    ):
        assert marker in guide, marker

    standalone = (ROOT / 'docs/STANDALONE.md').read_text(encoding='utf-8')
    assert 'R3a' in standalone and 'R3b-1' in standalone
    assert 'still contains Python' in standalone


def test_native_workflow_is_dispatch_only_pinned_and_never_publishes():
    workflow = (ROOT / '.github/workflows/native-r3b.yml').read_text(encoding='utf-8')
    for marker in (
        'workflow_dispatch',
        'ziglang==0.13.0',
        'ubuntu-latest',
        'windows-latest',
        'macos-latest',
        'python scripts/build_native_binary.py',
        'tests/test_native_binary_r3b.py',
        'upload-artifact@v4',
    ):
        assert marker in workflow, marker
    for forbidden in ('twine upload', 'gh release create', 'publish: true',
                      'aquasecurity/trivy-action@master'):
        assert forbidden not in workflow


def test_r3b1_does_not_change_the_frozen_core_surface():
    report = core_freeze_report()
    assert report['freeze']['gate'] == 'PASS'
    assert report['freeze']['digest'] == FROZEN_DIGEST
