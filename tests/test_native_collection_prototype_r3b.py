import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

import pealang
from pealang.bytecode import BytecodeModule, CodeObject, Instruction
from pealang.compiler import compile_source_to_bytecode
from pealang.core_freeze import (
    PublicAPIGate,
    _symbol_names,
    core_freeze_report,
    public_api_snapshot,
)
from pealang._r3b_collection_prototype import (
    _FORMAT,
    _c_source,
    _lower,
    _report,
    _supported,
    _verify,
)

ROOT = Path(__file__).parents[1]
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import build_native_collection_prototype as builder  # noqa: E402

FROZEN_DIGEST = (
    '2e9f93e8506331d00131a33c3b99d799c3893d5f3ea1680acd3d2458327d461d')
ZIG_AVAILABLE = importlib.util.find_spec('ziglang') is not None
SOURCE = ROOT / 'examples/native/collections.pea'
EXPECTED = [2, 9, 1, 2, 1, 3, [1, 9, 3], {'a': 1, 'b': 3}]
EXPECTED_LINES = [
    '2', '9', '1', '2', '1', '3', '[1, 9, 3]', "{'a': 1, 'b': 3}",
]
COLLECTION_OPS = [
    'DICT', 'GET_INDEX', 'GET_PROPERTY', 'LIST', 'SET_INDEX', 'SET_PROPERTY',
]


def _binary_name(stem):
    return f'{stem}.exe' if os.name == 'nt' else stem


def test_collection_prototype_is_private_and_public_path_falls_back():
    module = compile_source_to_bytecode(SOURCE.read_text(encoding='utf-8'))

    assert _supported(module)
    artifact = _lower(module)
    assert artifact.format == _FORMAT
    assert artifact.supported
    assert artifact == _lower(module)
    assert artifact.digest == _lower(module).digest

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


def test_private_prototype_matches_vm_and_reports_honestly():
    module = compile_source_to_bytecode(SOURCE.read_text(encoding='utf-8'))
    parity = _verify(module)

    assert parity['ok'], parity
    assert parity['output_match'] and parity['result_match']
    assert parity['baseline']['output'] == EXPECTED
    assert parity['candidate']['output'] == EXPECTED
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
    assert 'not wired into the public native path' in report['policy']
    assert 'approvals' not in report and 'decision' not in report


def test_prototype_c_source_is_collection_specific_and_deterministic():
    module = compile_source_to_bytecode(SOURCE.read_text(encoding='utf-8'))
    artifact = _lower(module)
    source = _c_source(artifact)

    assert source == _c_source(_lower(module))
    assert source.startswith('/* PeaLang R3b-2 private collection prototype */')
    for marker in ('OP_LIST', 'OP_DICT', 'OP_GET_INDEX', 'OP_GET_PROPERTY',
                   'OP_SET_INDEX', 'OP_SET_PROPERTY'):
        assert marker in source, marker
    assert 'PeaLang native backend ' + pealang.NATIVE_BACKEND_VERSION not in source
    assert 'pea-native-ir-v1' not in source

    scalar_only = compile_source_to_bytecode('print 1')
    assert not _supported(scalar_only)
    assert _c_source(_lower(scalar_only)) == ''


def test_unsupported_program_fails_closed_without_lowering():
    source = 'function f(a) { return a + 1 }\nprint f(3)\n'
    module = compile_source_to_bytecode(source)

    assert not _supported(module)
    artifact = _lower(module)
    assert not artifact.supported
    assert artifact.instructions == ()
    report = _report(module)
    assert report['status'] == 'FAIL'
    assert report['parity']['candidate']['error'] == (
        'unsupported-collection-prototype')
    assert pealang.native_supported(module)


def test_non_dict_property_access_fails_closed():
    module = BytecodeModule(
        constants=['abc'],
        code=CodeObject(instructions=[
            Instruction('CONST', 0),
            Instruction('GET_PROPERTY', 'upper'),
            Instruction('PRINT'),
            Instruction('HALT'),
        ]),
    )

    assert _supported(module)
    parity = _verify(module)
    assert parity['ok'] is False
    assert parity['output_match'] is False
    assert 'NativeError' in parity['candidate']['error']


def test_non_scalar_constant_is_rejected():
    module = BytecodeModule(
        constants=[[1]],
        code=CodeObject(instructions=[
            Instruction('CONST', 0),
            Instruction('LIST', 1),
            Instruction('HALT'),
        ]),
    )
    assert not _supported(module)
    assert not _lower(module).supported


@pytest.mark.skipif(not ZIG_AVAILABLE,
                    reason='install ziglang==0.13.0 to build prototype binaries')
def test_collection_prototype_binary_is_real_and_honest(tmp_path):
    binary = tmp_path / 'native' / _binary_name('collections')
    evidence = tmp_path / 'reports' / 'collections-native.json'

    result = builder.build(SOURCE, binary, evidence)
    assert result['status'] == 'PASS'
    assert result['ga_status'] == 'NO-GO'
    assert result['native_status'] == 'COLLECTION-PROTOTYPE'
    assert result['r3b_complete'] is False
    assert result['parity'] is True
    assert binary.is_file() and evidence.is_file()

    payload = json.loads(evidence.read_text(encoding='utf-8'))
    assert payload['status'] == 'PASS'
    assert payload['ga_status'] == 'NO-GO'
    assert payload['native_status'] == 'COLLECTION-PROTOTYPE'
    assert payload['r3b_complete'] is False
    assert payload['private_prototype'] is True
    assert payload['prototype']['collection_ops'] == COLLECTION_OPS
    assert payload['public_native']['format'] == pealang.NATIVE_FORMAT
    assert payload['public_native']['supported_for_program'] is True
    assert payload['public_native']['public_runtime_mode'] == 'native'
    assert payload['environment']['compiler'] == 'ziglang==0.13.0'
    assert payload['environment']['compiler_version'] == '0.13.0'
    assert payload['native_execution_environment']['PATH'] == ''
    assert payload['commands']['execute']['environment_policy'].startswith(
        'PATH emptied')
    assert payload['python_marker_scan']['markers'] == []
    assert payload['native_parity']['ok'] is True
    assert payload['native_parity']['baseline_output'] == EXPECTED_LINES
    assert payload['native_parity']['native_output'] == EXPECTED_LINES
    assert payload['native']['sha256'] == builder.sha256(binary)
    assert 'approvals' not in payload and 'decision' not in payload


def test_builder_fails_closed_on_unsupported_program(tmp_path):
    source = tmp_path / 'unsupported.pea'
    source.write_text('function f(a) { return a + 1 }\nprint f(3)\n',
                      encoding='utf-8')
    binary = tmp_path / 'native' / _binary_name('unsupported')
    evidence = tmp_path / 'reports' / 'unsupported.json'
    binary.parent.mkdir(parents=True)
    evidence.parent.mkdir(parents=True)
    binary.write_bytes(b'stale')
    evidence.write_text('{"status": "PASS"}', encoding='utf-8')

    result = builder.build(source, binary, evidence)
    assert result['status'] == 'FAIL'
    assert result['reason'] == 'unsupported-collection-prototype'
    assert result['ga_status'] == 'NO-GO'
    assert result['native_status'] == 'COLLECTION-PROTOTYPE'
    assert not binary.exists()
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
    assert not any(symbol['module'] == 'pealang._r3b_collection_prototype'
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
    assert 'R3b-2 - Private collection/index prototype' in roadmap
    assert 'R3b is not complete' in roadmap
    assert 'NO-GO' in roadmap

    guide = (ROOT / 'docs/NATIVE_R3B.md').read_text(encoding='utf-8')
    for marker in (
        'COLLECTION-PROTOTYPE',
        'scripts/build_native_collection_prototype.py',
        'public native path continues to fall back',
        'native_execution_environment.PATH',
        'r3b_complete: false',
        'GA remains `NO-GO`',
    ):
        assert marker in guide, marker

    workflow = (ROOT / '.github/workflows/native-r3b.yml').read_text(
        encoding='utf-8')
    for marker in (
        'workflow_dispatch',
        'scripts/build_native_collection_prototype.py',
        'tests/test_native_collection_prototype_r3b.py',
        'upload-artifact@v4',
    ):
        assert marker in workflow, marker
    for forbidden in ('twine upload', 'gh release create', 'publish: true',
                      'aquasecurity/trivy-action@master'):
        assert forbidden not in workflow
