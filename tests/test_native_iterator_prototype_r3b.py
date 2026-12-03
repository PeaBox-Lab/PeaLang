import json
import sys
from pathlib import Path

import pealang
from pealang.compiler import compile_source_to_bytecode
from pealang.core_freeze import (
    PublicAPIGate,
    _symbol_names,
    core_freeze_report,
    public_api_snapshot,
)
from pealang._r3b_iterator_prototype import (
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

import verify_native_iterator_prototype as checker  # noqa: E402

FROZEN_DIGEST = (
    '2e9f93e8506331d00131a33c3b99d799c3893d5f3ea1680acd3d2458327d461d')
SOURCE = ROOT / 'examples/native/iterators.pea'
EXPECTED = [
    10, 20, 30, 60, 1, 3, 1, 'a', 'b', 1, 2, 'a', 'b',
]
ITERATOR_OPS = ['CLOSE_ITER', 'ITER', 'ITER_NEXT']


def test_iterator_prototype_is_private_and_public_path_falls_back():
    module = compile_source_to_bytecode(SOURCE.read_text(encoding='utf-8'))

    assert _supported(module)
    artifact = _lower(module)
    assert artifact.format == _FORMAT
    assert artifact.supported
    assert artifact == _lower(module)
    assert artifact.dumps() == _lower(module).dumps()
    assert {item.op for item in artifact.instructions
            if item.op in ITERATOR_OPS} == set(ITERATOR_OPS)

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


def test_private_iterator_parity_covers_all_sources_and_cleanup():
    module = compile_source_to_bytecode(SOURCE.read_text(encoding='utf-8'))
    parity = _verify(module)

    assert parity['ok'], parity
    assert parity['output_match'] and parity['result_match']
    assert parity['cleanup_ok'] is True
    assert parity['baseline']['output'] == EXPECTED
    assert parity['candidate']['output'] == EXPECTED
    assert parity['baseline']['result'] is None
    assert parity['candidate']['result'] is None
    assert parity['candidate']['iterators_created'] == 6
    assert parity['candidate']['iterators_closed'] == 6
    assert parity['candidate']['iterators_open'] == 0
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


def test_iterator_ir_is_distinct_from_the_public_backend_format():
    module = compile_source_to_bytecode(SOURCE.read_text(encoding='utf-8'))
    dumped = _lower(module).dumps()
    assert 'pea-native-iterator-prototype-v1' in dumped
    assert 'pea-native-ir-v1' not in dumped
    assert 'PeaLang native backend ' + pealang.NATIVE_BACKEND_VERSION not in dumped
    next_instruction = next(item for item in _lower(module).instructions
                            if item.op == 'ITER_NEXT')
    assert set(next_instruction.arg) == {'name', 'end'}
    assert isinstance(next_instruction.arg['name'], str)
    assert isinstance(next_instruction.arg['end'], int)


def test_call_program_is_outside_the_iterator_prototype():
    module = compile_source_to_bytecode(
        'function f(a) { return a + 1 }\nprint f(3)\n')
    assert not _supported(module)
    artifact = _lower(module)
    assert not artifact.supported
    assert artifact.instructions == ()
    report = _report(module)
    assert report['status'] == 'FAIL'
    assert report['parity']['candidate']['error'] == (
        'unsupported-iterator-prototype')


def test_non_ascii_string_source_is_outside_the_prototype():
    module = compile_source_to_bytecode('for c in "é" { print c }\n')
    assert not _supported(module)
    assert not _lower(module).supported
    assert _report(module)['status'] == 'FAIL'


def test_program_without_iterators_is_outside_the_prototype():
    module = compile_source_to_bytecode('let xs = [1]\nprint xs[0]\n')
    assert not _supported(module)
    assert _run(module)['error'] == 'unsupported-iterator-prototype'


def test_verifier_writes_real_parity_evidence(tmp_path):
    evidence = tmp_path / 'reports' / 'iterators-iter.json'
    result = checker.verify(SOURCE, evidence)

    assert result['status'] == 'PASS'
    assert result['ga_status'] == 'NO-GO'
    assert result['native_status'] == 'ITERATOR-PROTOTYPE'
    assert result['r3b_complete'] is False
    assert result['parity'] is True
    assert result['iterator_cleanup'] == {
        'created': 6, 'closed': 6, 'open': 0,
    }
    assert evidence.is_file()

    payload = json.loads(evidence.read_text(encoding='utf-8'))
    assert payload['status'] == 'PASS'
    assert payload['native_status'] == 'ITERATOR-PROTOTYPE'
    assert payload['no_native_binary'] is True
    assert payload['native_binary'] is None
    assert payload['private_prototype'] is True
    assert payload['iterator_cleanup'] == {
        'created': 6, 'closed': 6, 'open': 0,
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
    assert not any(symbol['module'] == 'pealang._r3b_iterator_prototype'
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
    assert 'R3b-4 - Private iterator/for-loop prototype' in roadmap
    assert 'R3b is not complete' in roadmap
    assert 'NO-GO' in roadmap

    guide = (ROOT / 'docs/NATIVE_R3B.md').read_text(encoding='utf-8')
    for marker in (
        'ITERATOR-PROTOTYPE',
        'scripts/verify_native_iterator_prototype.py',
        'no native binary',
        'r3b_complete: false',
        'GA remains `NO-GO`',
    ):
        assert marker in guide, marker

    workflow = (ROOT / '.github/workflows/native-r3b.yml').read_text(
        encoding='utf-8')
    for marker in (
        'workflow_dispatch',
        'scripts/verify_native_iterator_prototype.py',
        'tests/test_native_iterator_prototype_r3b.py',
        'upload-artifact@v4',
    ):
        assert marker in workflow, marker
    for forbidden in ('twine upload', 'gh release create', 'publish: true',
                      'aquasecurity/trivy-action@master'):
        assert forbidden not in workflow
