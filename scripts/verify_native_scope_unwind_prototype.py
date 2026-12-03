"""Verify the private R3b-15 exceptional scope-unwind prototype against the VM.
"""
from __future__ import annotations
import argparse, json, sys
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for c in (ROOT, SCRIPTS):
    if str(c) not in sys.path: sys.path.insert(0, str(c))
from build_native_binary import display, scrub, sha256  # noqa: E402
from pealang import __version__ as VERSION  # noqa: E402
from pealang.compiler import compile_source_to_bytecode  # noqa: E402
from pealang._r3b_scope_unwind_prototype import _FORMAT, _report  # noqa: E402
NATIVE_STATUS = 'SCOPE-UNWIND-PROTOTYPE'
SCOPE = 'private exceptional scope-unwind native-lowering; typed/untyped catch; no native binary'

def _failure(evidence, reason, **fields):
    evidence.unlink(missing_ok=True)
    r = {'format':_FORMAT,'version':VERSION,'status':'FAIL','ga_status':'NO-GO','native_status':NATIVE_STATUS,'r3b_complete':False,'reason':reason}
    r.update(fields); return r

def verify(source: Path, evidence: Path) -> dict:
    source, evidence = source.resolve(), evidence.resolve()
    evidence.parent.mkdir(parents=True, exist_ok=True)
    if not source.is_file(): return _failure(evidence,'source-file-missing',source=display(source))
    try:
        module = compile_source_to_bytecode(source.read_text(encoding='utf-8'), str(source.relative_to(ROOT)))
    except Exception as exc:
        return _failure(evidence,'source-compile-failed',source=display(source),error=f'{type(exc).__name__}: {exc}')
    report = _report(module)
    if report['status'] != 'PASS': return _failure(evidence,'prototype-parity-failed',source=display(source),report=report)
    payload = {'format':_FORMAT,'version':VERSION,'created_utc':datetime.now(timezone.utc).isoformat(),'status':'PASS','ga_status':'NO-GO','native_status':NATIVE_STATUS,'r3b_complete':False,'private_prototype':True,'native_binary':None,'no_native_binary':True,'scope':SCOPE,'policy':'real VM and private prototype execution only; no native binary, no synthetic PASS, no approval, no GA claim','source':{'path':display(source),'sha256':sha256(source)},'public_native':{'format':report['public_native_format'],'supported_for_program':report['public_native_supported'],'public_runtime_mode':'native' if report['public_native_supported'] else 'vm'},'prototype':report,'commands':{'check':'python scripts/verify_native_scope_unwind_prototype.py'}}
    evidence.write_text(json.dumps(scrub(payload, source.parent), indent=2, sort_keys=True)+'\n', encoding='utf-8')
    return {'status':'PASS','ga_status':'NO-GO','native_status':NATIVE_STATUS,'r3b_complete':False,'evidence':display(evidence),'parity':True}

def main(argv=None):
    ap=argparse.ArgumentParser(); ap.add_argument('--source',default='examples/native/scope_unwind.pea'); ap.add_argument('--evidence',default='reports/native-r3b/scope-unwind.json'); a=ap.parse_args(argv)
    r=verify(ROOT/a.source, ROOT/a.evidence); print(json.dumps(r,indent=2,sort_keys=True)); return 0 if r['status']=='PASS' else 1

if __name__=='__main__': raise SystemExit(main())
