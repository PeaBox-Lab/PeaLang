import json
import sys
from pathlib import Path

import pytest

import pealang
from pealang.compiler import compile_source_to_bytecode
from pealang.core_freeze import PublicAPIGate, _symbol_names, core_freeze_report, public_api_snapshot
from pealang._r3b_nested_handler_prototype import _FORMAT, _lower, _report, _supported, _verify

ROOT = Path(__file__).parents[1]
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import verify_native_nested_handler_prototype as checker  # noqa: E402

FROZEN_DIGEST = '2e9f93e8506331d00131a33c3b99d799c3893d5f3ea1680acd3d2458327d461d'
SOURCE = ROOT / 'examples/native/nested_handlers.pea'


def test_nested_handler_prototype_is_private_and_public_path_dispatches():
    module = compile_source_to_bytecode(SOURCE.read_text(encoding='utf-8'), SOURCE.name)
    assert _supported(module)
    artifact = _lower(module)
    assert artifact.format == _FORMAT
    assert artifact.supported
    assert pealang.native_supported(module)
    public_artifact = pealang.compile_native(module)
    assert public_artifact.supported
    assert public_artifact.format != pealang.NATIVE_FORMAT or public_artifact.instructions

    output = []
    runtime = pealang.NativeRuntime(output.append)
    runtime.run(module)
    assert len(output) == 2
    assert getattr(output[0], 'get', lambda *_: None)('message') == 'inner'
    assert output[1] == 'after'
    assert runtime.last_report['mode'] == 'native'


def test_private_nested_handler_parity():
    module = compile_source_to_bytecode(SOURCE.read_text(encoding='utf-8'))
    parity = _verify(module)
    assert parity['ok'], parity
    assert parity['output_match'] and parity['result_match']
    assert parity['public_native_supported'] is True
    report = _report(module)
    assert report['status'] == 'PASS'
    assert report['ga_status'] == 'NO-GO'
    assert report['r3b_complete'] is False


def test_nested_handler_ir_is_distinct():
    module = compile_source_to_bytecode(SOURCE.read_text(encoding='utf-8'))
    dumped = _lower(module).dumps()
    assert 'pea-native-nested-handler-prototype-v1' in dumped
    assert 'pea-native-ir-v1' not in dumped


@pytest.mark.parametrize('source', (
    'try {\n  print 1\n} finally {\n  print 2\n}\n',
    'import "missing.pea" as lib\nprint lib.value\n',
))
def test_out_of_domain_nested_handler_programs_fail_closed(source):
    module = compile_source_to_bytecode(source)
    assert not _supported(module)
    report = _report(module)
    assert report['status'] == 'FAIL'
    assert report['ga_status'] == 'NO-GO'


def test_verifier_writes_real_parity_evidence(tmp_path):
    evidence = tmp_path / 'reports' / 'nested-handlers.json'
    result = checker.verify(SOURCE, evidence)
    assert result['status'] == 'PASS'
    assert result['ga_status'] == 'NO-GO'
    assert result['native_status'] == 'NESTED-HANDLER-PROTOTYPE'
    assert result['r3b_complete'] is False
    assert result['parity'] is True
    assert evidence.is_file()
    payload = json.loads(evidence.read_text(encoding='utf-8'))
    assert payload['no_native_binary'] is True
    assert payload['public_native']['public_runtime_mode'] == 'native'


def test_frozen_core_public_api_and_manifest_are_unchanged():
    freeze = core_freeze_report()
    assert freeze['freeze']['gate'] == 'PASS'
    assert freeze['freeze']['digest'] == FROZEN_DIGEST
    baseline = json.loads((ROOT / 'PUBLIC_API_SNAPSHOT.json').read_text(encoding='utf-8'))
    current = public_api_snapshot(ROOT / 'pealang')
    api = PublicAPIGate().compare(_symbol_names(baseline), _symbol_names(current))
    assert api['gate'] == 'PASS'
    assert not api['removed']
    assert len(api['added']) == 94
    assert not any(s['module'] == 'pealang._r3b_nested_handler_prototype' for s in current['symbols'])
    manifest = json.loads((ROOT / 'RELEASE_MANIFEST.json').read_text(encoding='utf-8'))
    for key, expected in (('pytest_tests_passed', 436), ('conformance_cases_passed', 500),
                          ('fuzz_iterations', 250), ('tests_failed', 0), ('status', 'PASS')):
        assert manifest[key] == expected
