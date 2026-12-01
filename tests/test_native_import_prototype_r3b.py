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
from pealang._r3b_import_prototype import (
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

import verify_native_import_prototype as checker  # noqa: E402

FROZEN_DIGEST = (
    '2e9f93e8506331d00131a33c3b99d799c3893d5f3ea1680acd3d2458327d461d')
SOURCE = ROOT / 'examples/native/imports.pea'
MODULE_SOURCE = ROOT / 'examples/native/imports_lib.pea'
EXPECTED = [7, 7]


def _fixture():
    main = compile_source_to_bytecode(
        SOURCE.read_text(encoding='utf-8'), 'examples/native/imports.pea')
    child = compile_source_to_bytecode(
        MODULE_SOURCE.read_text(encoding='utf-8'), 'imports_lib.pea')
    return main, {'imports_lib.pea': child}


def test_import_prototype_is_private_and_public_path_falls_back():
    main, modules = _fixture()

    assert _supported(main, modules)
    artifact = _lower(main, modules)
    assert artifact.format == _FORMAT
    assert artifact.supported
    assert artifact == _lower(main, modules)
    assert artifact.dumps() == _lower(main, modules).dumps()
    assert len(artifact.instructions) == 9
    assert [module.exports for module in artifact.modules] == [('value',)]

    assert not pealang.native_supported(main)
    public_artifact = pealang.compile_native(main)
    assert not public_artifact.supported
    assert public_artifact.format == pealang.NATIVE_FORMAT
    assert public_artifact.instructions == ()

    output = []
    runtime = pealang.NativeRuntime(output.append)
    runtime.run(main)
    assert output == EXPECTED
    assert runtime.last_report['mode'] == 'vm'


def test_private_import_parity_covers_output_result_and_cache():
    main, modules = _fixture()
    parity = _verify(main, modules)

    assert parity['ok'], parity
    assert parity['output_match'] and parity['result_match']
    assert parity['import_cache_match'] is True
    assert parity['baseline']['output'] == EXPECTED
    assert parity['candidate']['output'] == EXPECTED
    assert parity['baseline']['result'] is None
    assert parity['candidate']['result'] is None
    assert parity['baseline']['loader_calls'] == 1
    assert parity['candidate']['module_loads'] == 1
    assert 'error' not in parity['candidate']
    assert parity['public_native_supported'] is False
    assert parity['public_native_format'] == pealang.NATIVE_FORMAT

    report = _report(main, modules)
    assert report['status'] == 'PASS'
    assert report['format'] == _FORMAT
    assert report['private_prototype'] is True
    assert report['prototype_supported'] is True
    assert report['artifact_digest'] == _lower(main, modules).digest
    assert report['ga_status'] == 'NO-GO'
    assert report['r3b_complete'] is False
    assert 'in-memory loader' in report['policy']
    assert 'approvals' not in report and 'decision' not in report


def test_import_ir_is_distinct_from_the_public_backend_format():
    main, modules = _fixture()
    dumped = _lower(main, modules).dumps()
    assert 'pea-native-import-prototype-v1' in dumped
    assert 'pea-native-ir-v1' not in dumped
    assert 'PeaLang native backend ' + pealang.NATIVE_BACKEND_VERSION not in dumped


@pytest.mark.parametrize('source', (
    'import "missing.pea" as lib\nprint lib.value\n',
    'import "imports_lib.pea" as len\nprint len.value\n',
    'import "imports_lib.pea" as lib\nprint lib\n',
    'let x = 7\nprint x.value\n',
))
def test_out_of_domain_import_programs_fail_closed(source):
    main = compile_source_to_bytecode(source)
    _, modules = _fixture()

    assert not _supported(main, modules)
    artifact = _lower(main, modules)
    assert not artifact.supported
    assert artifact.instructions == ()
    report = _report(main, modules)
    assert report['status'] == 'FAIL'
    assert report['parity']['candidate']['error'] == (
        'unsupported-import-prototype')
    assert report['ga_status'] == 'NO-GO'
    assert report['r3b_complete'] is False


@pytest.mark.parametrize('child_source', (
    'import "other.pea" as other\nexport other\n',
    'function f(){return 1}\nexport f\n',
    'let value = [1]\nexport value\n',
))
def test_out_of_domain_child_modules_fail_closed(child_source):
    main, modules = _fixture()
    child = compile_source_to_bytecode(child_source, 'imports_lib.pea')

    assert not _supported(main, {'imports_lib.pea': child})
    report = _report(main, {'imports_lib.pea': child})
    assert report['status'] == 'FAIL'
    assert report['parity']['candidate']['error'] == (
        'unsupported-import-prototype')


def test_runner_rejects_unknown_import_path_at_execution_time():
    main = compile_source_to_bytecode(
        'import "unknown.pea" as lib\nprint lib.value\n')
    candidate = _run(main, {})
    assert candidate['error'] == 'unsupported-import-prototype'


def test_verifier_writes_real_parity_evidence(tmp_path):
    evidence = tmp_path / 'reports' / 'imports-module.json'
    result = checker.verify(SOURCE, MODULE_SOURCE, evidence)

    assert result['status'] == 'PASS'
    assert result['ga_status'] == 'NO-GO'
    assert result['native_status'] == 'IMPORT-PROTOTYPE'
    assert result['r3b_complete'] is False
    assert result['parity'] is True
    assert result['output'] == EXPECTED
    assert result['module_loads'] == 1
    assert evidence.is_file()

    payload = json.loads(evidence.read_text(encoding='utf-8'))
    assert payload['status'] == 'PASS'
    assert payload['native_status'] == 'IMPORT-PROTOTYPE'
    assert payload['no_native_binary'] is True
    assert payload['native_binary'] is None
    assert payload['private_prototype'] is True
    assert payload['module_source']['binding_path'] == 'imports_lib.pea'
    assert payload['public_native']['format'] == pealang.NATIVE_FORMAT
    assert payload['public_native']['supported_for_program'] is False
    assert payload['public_native']['public_runtime_mode'] == 'vm'
    assert payload['prototype']['parity']['baseline']['output'] == EXPECTED
    assert payload['prototype']['parity']['candidate']['output'] == EXPECTED
    assert payload['prototype']['parity']['import_cache_match'] is True
    assert 'approvals' not in payload and 'decision' not in payload


def test_verifier_removes_stale_evidence_on_failure(tmp_path):
    evidence = tmp_path / 'reports' / 'missing.json'
    evidence.parent.mkdir(parents=True)
    evidence.write_text('{"status": "PASS"}', encoding='utf-8')

    result = checker.verify(SOURCE, tmp_path / 'missing.pea', evidence)
    assert result['status'] == 'FAIL'
    assert result['reason'] == 'module-source-file-missing'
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
    assert len(api['added']) == 92
    assert not any(symbol['module'] == 'pealang._r3b_import_prototype'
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
    assert 'R3b-9 - Private import/module prototype' in roadmap
    assert 'R3b is not complete' in roadmap
    assert 'NO-GO' in roadmap

    guide = (ROOT / 'docs/NATIVE_R3B.md').read_text(encoding='utf-8')
    for marker in (
        'IMPORT-PROTOTYPE',
        'scripts/verify_native_import_prototype.py',
        'neither runtime performs filesystem',
        'r3b_complete: false',
        'GA remains `NO-GO`',
    ):
        assert marker in guide, marker

    workflow = (ROOT / '.github/workflows/native-r3b.yml').read_text(
        encoding='utf-8')
    for marker in (
        'workflow_dispatch',
        'scripts/verify_native_import_prototype.py',
        'tests/test_native_import_prototype_r3b.py',
        'upload-artifact@v4',
    ):
        assert marker in workflow, marker
    for forbidden in ('twine upload', 'gh release create', 'publish: true',
                      'aquasecurity/trivy-action@master'):
        assert forbidden not in workflow
