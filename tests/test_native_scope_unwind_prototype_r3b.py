import json, sys
from pathlib import Path
import pytest
import pealang
from pealang.compiler import compile_source_to_bytecode
from pealang.core_freeze import PublicAPIGate, _symbol_names, core_freeze_report, public_api_snapshot
from pealang._r3b_scope_unwind_prototype import _FORMAT, _lower, _report, _supported, _verify
ROOT = Path(__file__).parents[1]
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path: sys.path.insert(0, str(SCRIPTS))
import verify_native_scope_unwind_prototype as checker  # noqa: E402
FROZEN_DIGEST = '2e9f93e8506331d00131a33c3b99d799c3893d5f3ea1680acd3d2458327d461d'
SOURCE = ROOT / 'examples/native/scope_unwind.pea'

def test_scope_unwind_prototype_is_supported_and_public_path_dispatches():
    module = compile_source_to_bytecode(SOURCE.read_text(encoding='utf-8'), SOURCE.name)
    assert _supported(module)
    artifact = _lower(module)
    assert artifact.format == _FORMAT and artifact.supported
    assert pealang.native_supported(module)
    out=[]; rt=pealang.NativeRuntime(out.append); rt.run(module)
    assert out == ['in', 'caught']
    assert rt.last_report['mode'] == 'native'

def test_scope_unwind_parity_and_report():
    module = compile_source_to_bytecode(SOURCE.read_text(encoding='utf-8'))
    parity = _verify(module)
    assert parity['ok'], parity
    assert parity['output_match'] and parity['scope_match'] and parity['dispose_match']
    report = _report(module)
    assert report['status']=='PASS' and report['ga_status']=='NO-GO' and report['r3b_complete'] is False

def test_scope_unwind_verifier_writes_evidence(tmp_path):
    evidence = tmp_path / 'reports' / 'scope-unwind.json'
    result = checker.verify(SOURCE, evidence)
    assert result['status']=='PASS' and result['parity'] is True
    payload = json.loads(evidence.read_text(encoding='utf-8'))
    assert payload['native_status']=='SCOPE-UNWIND-PROTOTYPE'
    assert payload['no_native_binary'] is True

def test_scope_unwind_typed_catch_parity():
    src = """
try {
  using r = "res" {
    throw "boom"
  }
} catch Exception e {
  print "caught"
}
"""
    module = compile_source_to_bytecode(src)
    assert _supported(module)
    parity = _verify(module)
    assert parity['ok'], parity
    assert parity['candidate']['output'] == ['caught']
    assert parity['candidate']['scope'] == {'active': [], 'history': ['r']}


def test_scope_unwind_typed_catch_field_read():
    src = """
try {
  using r = "res" {
    throw "boom"
  }
} catch Exception e {
  print e["kind"]
}
"""
    module = compile_source_to_bytecode(src)
    assert _supported(module)
    parity = _verify(module)
    assert parity['ok'], parity
    assert parity['candidate']['output'] == parity['baseline']['output']


def test_frozen_core_public_api_and_manifest_are_unchanged():
    freeze = core_freeze_report()
    assert freeze['freeze']['gate'] == 'PASS'
    assert freeze['freeze']['digest'] == FROZEN_DIGEST
    baseline = json.loads((ROOT / 'PUBLIC_API_SNAPSHOT.json').read_text(encoding='utf-8'))
    current = public_api_snapshot(ROOT / 'pealang')
    api = PublicAPIGate().compare(_symbol_names(baseline), _symbol_names(current))
    assert api['gate'] == 'PASS' and not api['removed']
    assert len(api['added']) == 94
    assert not any(s['module'] == 'pealang._r3b_scope_unwind_prototype' for s in current['symbols'])
    manifest = json.loads((ROOT / 'RELEASE_MANIFEST.json').read_text(encoding='utf-8'))
    for k,e in (('pytest_tests_passed',436),('conformance_cases_passed',500),('fuzz_iterations',250),('tests_failed',0),('status','PASS')):
        assert manifest[k]==e
