"""Private R3b-15 exceptional scope-unwind native-lowering module.

Not in the public API snapshot or analysis namespaces. Supported shapes are
dispatched by the public native backend (Python-native dispatch). Prototypes
module-level ``using`` scopes with exceptional unwinding through simple string
throws and typed or untyped, optionally bound catch handlers. Checks real VM
parity for output, result, scope state, and dispose log. No native binary.
R3b not complete.
"""
from __future__ import annotations
import hashlib, json
from dataclasses import dataclass
from typing import Any, Callable
from .bytecode import BytecodeModule
from .error_values import error_value_from_raw, matches_error
from .native_backend import (BINARY_OPS, MAX_NATIVE_INSTRUCTIONS, NATIVE_FORMAT, NATIVE_OPS,
    NativeError, NativeInstruction, _NativeFrame, _binary, _decode_constant, _encode_constant, native_supported)
from .resource_scopes import ResourceScopeManager

_FORMAT = 'pea-native-scope-unwind-prototype-v1'
_ALLOWED_OPS = frozenset(NATIVE_OPS) | {'PUSH_HANDLER','POP_HANDLER','RAISE','SCOPE_ENTER','SCOPE_EXIT','GET_INDEX'}

class _Disposable:
    def __init__(self, name: str, log: list[str]): self.name=name; self.log=log
    def close(self): self.log.append('close '+self.name)

@dataclass(frozen=True)
class _Artifact:
    source_name:str; format:str; instructions:tuple; constants:tuple; digest:str; supported:bool
    def to_dict(self):
        return {'source_name':self.source_name,'format':self.format,'instructions':[i.to_dict() for i in self.instructions],'constants':list(self.constants),'digest':self.digest,'supported':self.supported}
    def dumps(self): return json.dumps(self.to_dict(), sort_keys=True, default=str)

@dataclass(frozen=True)
class _Handler:
    catch:int; end:int; name:str|None; catch_type:str|None; stack_size:int; scope_depth:int

def _valid_const(constants,arg): return isinstance(arg,int) and not isinstance(arg,bool) and 0<=arg<len(constants)
def _valid_jump(arg,size): return isinstance(arg,int) and not isinstance(arg,bool) and 0<=arg<=size

def _handler_regions(module):
    ins=module.code.instructions; size=len(ins); regions=[]
    for i,x in enumerate(ins):
        if x.op!='PUSH_HANDLER': continue
        a=x.arg
        if not isinstance(a,dict) or a.get('finally') is not None: return []
        catch=a.get('catch'); end=a.get('end'); name=a.get('name')
        catch_type=a.get('catch_type')
        if catch_type is not None and not isinstance(catch_type,str): return []
        if name is not None and not isinstance(name,str): return []
        if not (_valid_jump(catch,size) and _valid_jump(end,size) and i<catch<=end): return []
        depth=0; pop=None
        for pos in range(i+1,catch):
            if ins[pos].op=='PUSH_HANDLER': depth+=1
            elif ins[pos].op=='POP_HANDLER':
                if depth==0: pop=pos; break
                depth-=1
        if pop is None: return []
        regions.append({'push':i,'pop':pop,'catch':catch,'end':end,'name':name,'catch_type':catch_type})
    return regions

def _supported(module):
    if module.functions: return False
    ins=module.code.instructions; size=len(ins)
    has_handler=False; has_scope=False
    for i,x in enumerate(ins):
        if x.op not in _ALLOWED_OPS: return False
        if x.op in ('PUSH_HANDLER','POP_HANDLER','RAISE'): has_handler=True
        if x.op in ('SCOPE_ENTER','SCOPE_EXIT'): has_scope=True
        if x.op=='CONST' and not _valid_const(module.constants,x.arg): return False
        if x.op in ('JUMP','JUMP_IF_FALSE') and not _valid_jump(x.arg,size): return False
        if x.op=='PUSH_HANDLER':
            a=x.arg
            if not isinstance(a,dict) or a.get('finally') is not None: return False
            ct=a.get('catch_type')
            if ct is not None and not isinstance(ct,str): return False
            if not (_valid_jump(a.get('catch'),size) and _valid_jump(a.get('end'),size)): return False
        if x.op=='POP_HANDLER' and x.arg is not None: return False
        if x.op=='SCOPE_ENTER':
            a=x.arg
            if not isinstance(a,dict) or not isinstance(a.get('name'),str): return False
        if x.op=='RAISE':
            if i<1 or ins[i-1].op!='CONST': return False
            c=module.constants[ins[i-1].arg]
            if not isinstance(c,str): return False
    if not (has_handler and has_scope): return False
    return bool(_handler_regions(module))

def _scope_state(manager):
    return {'active':[s.name for s in manager.scopes], 'history':list(manager.history)}

def _lower(module):
    if not _supported(module):
        d=hashlib.sha256(f'{module.source_name}:{_FORMAT}:unsupported'.encode()).hexdigest()
        return _Artifact(module.source_name,_FORMAT,(),(),d,False)
    instructions=[]; constants=[]
    for v in module.constants:
        e=_encode_constant(v)
        if e is None: return _Artifact(module.source_name,_FORMAT,(),(),hashlib.sha256(b'bad').hexdigest(),False)
        constants.append(e)
    for x in module.code.instructions:
        arg=_encode_constant(module.constants[x.arg]) if x.op=='CONST' else x.arg
        instructions.append(NativeInstruction(x.op,arg,x.line))
    ir=tuple(instructions); ec=tuple(constants)
    d=hashlib.sha256(json.dumps({'format':_FORMAT,'source_name':module.source_name,'instructions':[i.to_dict() for i in ir],'constants':list(ec)},sort_keys=True).encode()).hexdigest()
    return _Artifact(module.source_name,_FORMAT,ir,ec,d,True)

def _close_scopes(frame_scopes, manager, depth=0):
    while len(frame_scopes)>depth:
        manager.exit(frame_scopes.pop())

def _execute(artifact, frame, state, manager, max_instructions, emit):
    from .vm import VMError
    if not artifact.supported: raise NativeError('unsupported scope-unwind prototype artifact')
    ins=artifact.instructions; count=len(ins)
    while not frame.halted and frame.ip < count:
        if frame.steps>=max_instructions: raise VMError('VM instruction limit exceeded')
        frame.steps+=1; x=ins[frame.ip]; op=x.op
        if op=='CONST': frame.stack.append(_decode_constant(x.arg))
        elif op=='NULL': frame.stack.append(None)
        elif op=='TRUE': frame.stack.append(True)
        elif op=='FALSE': frame.stack.append(False)
        elif op=='LOAD':
            if x.arg not in frame.env: raise VMError(f"Undefined variable '{x.arg}' at line {x.line}")
            frame.stack.append(frame.env[x.arg])
        elif op=='STORE': frame.env[x.arg]=frame.stack.pop()
        elif op=='POP': frame.stack.pop()
        elif op=='PRINT': emit(frame.stack.pop())
        elif op in BINARY_OPS:
            r=frame.stack.pop(); l=frame.stack.pop(); frame.stack.append(_binary(op,l,r))
        elif op=='NEG': frame.stack.append(-frame.stack.pop())
        elif op=='NOT': frame.stack.append(not bool(frame.stack.pop()))
        elif op=='GET_INDEX':
            b=frame.stack.pop(); a=frame.stack.pop(); frame.stack.append(a[b])
        elif op=='JUMP': frame.ip=x.arg; continue
        elif op=='JUMP_IF_FALSE':
            if not bool(frame.stack.pop()): frame.ip=x.arg; continue
        elif op=='PUSH_HANDLER':
            a=x.arg
            state['handlers'].append(_Handler(catch=a['catch'],end=a['end'],name=a.get('name'),catch_type=a.get('catch_type'),stack_size=len(frame.stack),scope_depth=len(state['scopes'])))
        elif op=='POP_HANDLER':
            if state['handlers']: state['handlers'].pop()
        elif op=='SCOPE_ENTER':
            a=x.arg; name=a['name'] if isinstance(a,dict) else a
            if not frame.stack: raise VMError('Stack underflow')
            value=frame.stack.pop()
            state['scopes'].append(manager.enter(name,value))
        elif op=='SCOPE_EXIT':
            if state['scopes']: manager.exit(state['scopes'].pop())
        elif op=='RAISE':
            if not frame.stack: raise VMError('Stack underflow')
            raw=frame.stack.pop(); record=error_value_from_raw(raw)
            if not record.get('source'): record['source']=artifact.source_name or '<input>'
            if record.get('line') is None: record['line']=x.line
            state['raised']+=1
            handled=False
            while state['handlers']:
                h=state['handlers'].pop()
                del frame.stack[h.stack_size:]
                _close_scopes(state['scopes'], manager, h.scope_depth)
                if not matches_error(record, h.catch_type):
                    continue
                if h.name is not None: frame.env[h.name]=record
                state['caught']+=1; frame.ip=h.catch; handled=True; break
            if not handled:
                _close_scopes(state['scopes'], manager, 0)
                raise NativeError('uncaught throw outside the prototype')
            continue
        elif op=='HALT': frame.halted=True
        else: raise NativeError(f'unsupported scope-unwind prototype op: {op}')
        frame.ip+=1

def _run(module, output=None, globals=None, dispose_log=None, max_instructions=MAX_NATIVE_INSTRUCTIONS):
    artifact=_lower(module)
    log=[] if dispose_log is None else dispose_log
    if not artifact.supported:
        return {'supported':False,'output':[],'result':None,'error':'unsupported-scope-unwind-prototype','artifact':artifact.to_dict(),'scope':{'active':[],'history':[]},'dispose_log':list(log),'handlers_open':0,'thrown':0,'caught':0}
    emitted=[] if output is None else output
    manager=ResourceScopeManager()
    frame=_NativeFrame(dict(globals or {}))
    state={'handlers':[],'scopes':[],'raised':0,'caught':0}
    try:
        _execute(artifact,frame,state,manager,max_instructions,emitted.append)
        # normal exit cleanup
        _close_scopes(state['scopes'], manager, 0)
        result=frame.stack[-1] if frame.stack else None
    except Exception as exc:
        return {'supported':True,'output':emitted,'result':None,'error':f'{type(exc).__name__}: {exc}','artifact':artifact.to_dict(),'scope':_scope_state(manager),'dispose_log':list(log),'handlers_open':len(state['handlers']),'thrown':state['raised'],'caught':state['caught']}
    return {'supported':True,'output':emitted,'result':result,'artifact':artifact.to_dict(),'scope':_scope_state(manager),'dispose_log':list(log),'handlers_open':len(state['handlers']),'thrown':state['raised'],'caught':state['caught']}

def _make_globals(log):
    return {'res': _Disposable('res', log)}

def _vm_run(module, globals=None, output=None, max_instructions=MAX_NATIVE_INSTRUCTIONS):
    from .vm import VirtualMachine
    manager=ResourceScopeManager(); emitted=[] if output is None else output
    vm=VirtualMachine(emitted.append, max_instructions=max_instructions, scope_manager=manager)
    result=vm.run(module, globals)
    return {'output':emitted,'result':result,'scope':_scope_state(manager),'instructions':vm.instructions}

def _verify(module, **kwargs):
    artifact=_lower(module)
    cand_log=[]
    candidate=_run(module, globals=_make_globals(cand_log), dispose_log=cand_log, max_instructions=kwargs.get('max_instructions',MAX_NATIVE_INSTRUCTIONS))
    if not artifact.supported:
        return {'ok':False,'format':_FORMAT,'artifact_digest':artifact.digest,'public_native_supported':native_supported(module),'public_native_format':NATIVE_FORMAT,'baseline':None,'candidate':candidate,'output_match':False,'result_match':False,'scope_match':False,'dispose_match':False,'cleanup_ok':False}
    base_log=[]
    baseline=_vm_run(module, globals=_make_globals(base_log), max_instructions=kwargs.get('max_instructions',MAX_NATIVE_INSTRUCTIONS))
    baseline['dispose_log']=list(base_log)
    output_match=baseline['output']==candidate['output']
    result_match=baseline['result']==candidate['result']
    scope_match=baseline['scope']==candidate['scope']
    dispose_match=baseline['dispose_log']==candidate['dispose_log']
    cleanup_ok = (not candidate['scope']['active'] and scope_match and dispose_match and candidate['handlers_open']==0)
    ok = ('error' not in candidate and output_match and result_match and cleanup_ok)
    return {'ok':ok,'format':_FORMAT,'artifact_digest':artifact.digest,'public_native_supported':native_supported(module),'public_native_format':NATIVE_FORMAT,'baseline':baseline,'candidate':candidate,'output_match':output_match,'result_match':result_match,'scope_match':scope_match,'dispose_match':dispose_match,'cleanup_ok':cleanup_ok}

def _report(module, **kwargs):
    artifact=_lower(module); parity=_verify(module, **kwargs)
    return {'status':'PASS' if parity['ok'] else 'FAIL','format':_FORMAT,'private_prototype':True,'prototype_supported':artifact.supported,'artifact_digest':artifact.digest,'public_native_supported':native_supported(module),'public_native_format':NATIVE_FORMAT,'parity':parity,'ga_status':'NO-GO','r3b_complete':False,'policy':'private exceptional scope-unwind prototype; no native binary; not wired as separate C artifact'}
