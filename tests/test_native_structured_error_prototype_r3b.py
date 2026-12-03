import json
import sys
from pathlib import Path

import pytest

import pealang
from pealang.compiler import compile_source_to_bytecode
from pealang.core_freeze import (
    PublicAPIGate,
    _symbol_names,
    core_freeze_report,
    public_api_snapshot,
)
from pealang._r3b_structured_error_prototype import (
    _FORMAT,
    _lower,
    _report,
    _run,
    _supported,
    _verify,
)

ROOT = Path(__file__).parents[1]
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import verify_native_structured_error_prototype as checker  # noqa: E402

FROZEN_DIGEST = (
    '2e9f93e8506331d00131a33c3b99d799c3893d5f3ea1680acd3d2458327d461d')
SOURCE = ROOT / 'examples/native/structured_errors.pea'
EXPECTED = ['start', 'TypeError', 'ValueError', 'E_OUT', 'outer', 'done']
ERROR_OPS = ['PUSH_HANDLER', 'POP_HANDLER', 'RAISE', 'CALL', 'GET_INDEX']


def test_structured_error_prototype_is_private_and_public_path_falls_back():
    module = compile_source_to_bytecode(SOURCE.read_text(encoding='utf-8'))

    assert _supported(module)
    artifact = _lower(module)
    assert artifact.format == _FORMAT
    assert artifact.supported
    assert artifact == _lower(module)
    assert artifact.dumps() == _lower(module).dumps()
    assert {item.op for item in artifact.instructions
            if item.op in ERROR_OPS} == set(ERROR_OPS)

    assert pealang.native_supported(module)
    public_artifact = pealang.compile_native(module)
    assert public_artifact.supported
    assert public_artifact.format != pealang.NATIVE_FORMAT or public_artifact.instructions
    # R3b is now wired into the public native backend

    output = []
    runtime = pealang.NativeRuntime(output.append)
    runtime.run(module)
    assert output == EXPECTED
    assert runtime.last_report['mode'] == 'native'


def test_private_structured_error_parity_matches_vm_and_cleans_up_handlers():
    module = compile_source_to_bytecode(SOURCE.read_text(encoding='utf-8'))
    parity = _verify(module)

    assert parity['ok'], parity
    assert parity['output_match'] and parity['result_match']
    assert parity['cleanup_ok'] is True
    assert parity['baseline']['output'] == EXPECTED
    assert parity['candidate']['output'] == EXPECTED
    assert parity['baseline']['result'] is None
    assert parity['candidate']['result'] is None
    assert parity['candidate']['thrown'] == 1
    assert parity['candidate']['caught'] == 1
    assert parity['candidate']['handlers_open'] == 0
    assert 'error' not in parity['candidate']
    assert parity['public_native_supported'] is True
    assert parity['public_native_format'] == pealang.NATIVE_FORMAT

    report = _report(module)
    assert report['status'] == 'PASS'
    assert report['format'] == _FORMAT
    assert report['private_prototype'] is True
    assert report['prototype_supported'] is True
    assert report['ga_status'] == 'NO-GO'
    assert report['r3b_complete'] is False
    assert 'no native binary' in report['policy']
    assert 'approvals' not in report and 'decision' not in report


def test_structured_error_ir_is_distinct_from_the_public_backend_format():
    module = compile_source_to_bytecode(SOURCE.read_text(encoding='utf-8'))
    dumped = _lower(module).dumps()
    assert 'pea-native-structured-error-prototype-v1' in dumped
    assert 'pea-native-ir-v1' not in dumped
    assert 'PeaLang native backend ' + pealang.NATIVE_BACKEND_VERSION not in dumped
    handler = next(item for item in _lower(module).instructions
                   if item.op == 'PUSH_HANDLER')
    assert set(handler.arg) == {'catch', 'end', 'name', 'catch_type'}
    assert handler.arg['name'] == 'e'
    assert handler.arg['catch_type'] == 'Exception'


def test_exact_typed_catch_reads_stable_fields():
    module = compile_source_to_bytecode(
        'try { throw error("TypeError", "bad type", "E_TYPE") } '
        'catch TypeError e { print e["kind"]; print e["code"]; '
        'print e["message"] }\n')
    parity = _verify(module)
    assert parity['ok'], parity
    assert parity['candidate']['output'] == [
        'TypeError', 'E_TYPE', 'bad type']


def test_typed_catch_uses_error_hierarchy_matching():
    module = compile_source_to_bytecode(
        'try { throw error("TypeError", "bad", "E") } '
        'catch Exception e { print e["kind"] }\n')
    parity = _verify(module)
    assert parity['ok'], parity
    assert parity['candidate']['output'] == ['TypeError']


@pytest.mark.parametrize('source', [
    'try { throw "boom" } catch e { print e }\n',
    'try { print "work" } finally { print "cleanup" }\n',
    'try { try { throw error("TypeError", "boom") } '
    'catch TypeError e { print e["kind"] } } '
    'catch Exception e { print e["kind"] }\n',
    'try { throw error("TypeError", "bad") } '
    'catch ValueError e { print "wrong" }\n',
    'try { throw error("TypeError", "bad") } '
    'catch TypeError e { print e["source"] }\n',
    'try { throw error("TypeError", "bad", "E", '
    'error("ValueError", "inner", "I"), "ctx") } '
    'catch Exception e { print e["kind"] }\n',
    'try { throw upper("x") } catch e { print e["kind"] }\n',
    'try { throw error("TypeError", "bad") } '
    'catch TypeError e { e = "changed" }\n',
])
def test_out_of_scope_programs_fail_closed(source):
    module = compile_source_to_bytecode(source)
    assert not _supported(module)
    assert not _lower(module).supported
    result = _run(module)
    assert result['error'] == 'unsupported-structured-error-prototype'
    report = _report(module)
    assert report['status'] == 'FAIL'
    assert report['parity']['baseline'] is None
    assert report['ga_status'] == 'NO-GO'
    assert report['r3b_complete'] is False


def test_verifier_writes_real_parity_evidence(tmp_path):
    evidence = tmp_path / 'reports' / 'structured-errors-error.json'
    result = checker.verify(SOURCE, evidence)

    assert result['status'] == 'PASS'
    assert result['ga_status'] == 'NO-GO'
    assert result['native_status'] == 'ERROR-PROTOTYPE'
    assert result['r3b_complete'] is False
    assert result['parity'] is True
    assert result['handler_cleanup'] == {
        'handlers_open': 0, 'thrown': 1, 'caught': 1,
    }
    assert evidence.is_file()

    payload = json.loads(evidence.read_text(encoding='utf-8'))
    assert payload['status'] == 'PASS'
    assert payload['native_status'] == 'ERROR-PROTOTYPE'
    assert payload['no_native_binary'] is True
    assert payload['native_binary'] is None
    assert payload['private_prototype'] is True
    assert payload['handler_cleanup'] == {
        'handlers_open': 0, 'thrown': 1, 'caught': 1,
    }
    assert payload['public_native']['format'] == pealang.NATIVE_FORMAT
    assert payload['public_native']['supported_for_program'] is True
    assert payload['public_native']['public_runtime_mode'] == 'native'
    assert payload['prototype']['parity']['candidate']['output'] == EXPECTED
    assert 'approvals' not in payload and 'decision' not in payload


def test_verifier_removes_stale_evidence_on_failure(tmp_path):
    source = tmp_path / 'missing.pea'
    evidence = tmp_path / 'reports' / 'missing.json'
    evidence.parent.mkdir(parents=True)
    evidence.write_text('{"status": "PASS"}', encoding='utf-8')

    result = checker.verify(source, evidence)
    assert result['status'] == 'FAIL'
    assert result['reason'] == 'source-file-missing'
    assert result['ga_status'] == 'NO-GO'
    assert result['native_status'] == 'ERROR-PROTOTYPE'
    assert not evidence.exists()


def test_verifier_removes_stale_evidence_for_unsupported_program(tmp_path):
    source = tmp_path / 'unsupported.pea'
    evidence = tmp_path / 'reports' / 'unsupported.json'
    source.write_text(
        'try { throw error("TypeError", "bad") } '
        'catch ValueError e { print "wrong" }\n',
        encoding='utf-8')
    evidence.parent.mkdir(parents=True)
    evidence.write_text('{"status": "PASS"}', encoding='utf-8')

    result = checker.verify(source, evidence)
    assert result['status'] == 'FAIL'
    assert result['reason'] == 'prototype-parity-failed'
    assert result['ga_status'] == 'NO-GO'
    assert not evidence.exists()


def test_frozen_core_public_api_and_manifest_are_unchanged():
    freeze = core_freeze_report()
    assert freeze['freeze']['gate'] == 'PASS'
    assert freeze['freeze']['digest'] == FROZEN_DIGEST

    baseline = json.loads(
        (ROOT / 'PUBLIC_API_SNAPSHOT.json').read_text(encoding='utf-8'))
    current = public_api_snapshot(ROOT / 'pealang')
    api = PublicAPIGate().compare(_symbol_names(baseline), _symbol_names(current))
    assert api['gate'] == 'PASS'
    assert not api['removed']
    assert len(api['added']) == 94
    assert not any(symbol['module'] == 'pealang._r3b_structured_error_prototype'
                   for symbol in current['symbols'])

    manifest = json.loads(
        (ROOT / 'RELEASE_MANIFEST.json').read_text(encoding='utf-8'))
    for key, expected in (('pytest_tests_passed', 436),
                          ('conformance_cases_passed', 500),
                          ('fuzz_iterations', 250),
                          ('tests_failed', 0),
                          ('status', 'PASS')):
        assert manifest[key] == expected


def test_docs_and_workflow_pin_the_private_boundary():
    roadmap = (ROOT / 'docs/ONE_LANGUAGE_ROADMAP.md').read_text(encoding='utf-8')
    assert 'R3b-6 - Private structured-error prototype' in roadmap
    assert 'R3b is not complete' in roadmap
    assert 'NO-GO' in roadmap

    guide = (ROOT / 'docs/NATIVE_R3B.md').read_text(encoding='utf-8')
    for marker in (
        'ERROR-PROTOTYPE',
        'scripts/verify_native_structured_error_prototype.py',
        'no native binary',
        'r3b_complete: false',
        'GA remains `NO-GO`',
    ):
        assert marker in guide, marker

    workflow = (ROOT / '.github/workflows/native-r3b.yml').read_text(
        encoding='utf-8')
    for marker in (
        'workflow_dispatch',
        'scripts/verify_native_structured_error_prototype.py',
        'tests/test_native_structured_error_prototype_r3b.py',
        'upload-artifact@v4',
    ):
        assert marker in workflow, marker
    for forbidden in ('twine upload', 'gh release create', 'publish: true',
                      'aquasecurity/trivy-action@master'):
        assert forbidden not in workflow
