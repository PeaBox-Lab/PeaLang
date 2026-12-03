"""Private R3b-14 nested handler prototype.

This module is private: it is not in the public API snapshot, analysis
namespaces, or the public native backend. It prototypes module-level nested
``PUSH_HANDLER``/``POP_HANDLER``/``RAISE`` control flow for simple string
throws with untyped, optionally bound catch names. It checks real VM parity for
output, result, and handler cleanup. It produces no native binary and does not
complete R3b. No evidence, approval, or GA claim is created here.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Callable

from .bytecode import BytecodeModule
from .error_values import error_value_from_raw, matches_error
from .native_backend import (
    BINARY_OPS, MAX_NATIVE_INSTRUCTIONS, NATIVE_FORMAT, NATIVE_OPS,
    NativeError, NativeInstruction, _NativeFrame, _binary, _decode_constant,
    _encode_constant, native_supported,
)

_FORMAT = 'pea-native-nested-handler-prototype-v1'
_HANDLER_OPS = ('PUSH_HANDLER', 'POP_HANDLER', 'RAISE')
_ALLOWED_OPS = frozenset(NATIVE_OPS) | frozenset(_HANDLER_OPS)


@dataclass(frozen=True)
class _NestedHandlerArtifact:
    source_name: str
    format: str
    instructions: tuple[NativeInstruction, ...]
    constants: tuple[dict[str, Any], ...]
    digest: str
    supported: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            'source_name': self.source_name,
            'format': self.format,
            'instructions': [item.to_dict() for item in self.instructions],
            'constants': list(self.constants),
            'digest': self.digest,
            'supported': self.supported,
        }

    def dumps(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, default=str)


@dataclass(frozen=True)
class _Handler:
    catch: int
    end: int
    name: str | None
    catch_type: str | None
    stack_size: int


def _valid_constant_index(constants: list[Any], arg: Any) -> bool:
    return (isinstance(arg, int) and not isinstance(arg, bool)
            and 0 <= arg < len(constants))


def _valid_jump(arg: Any, size: int) -> bool:
    return (isinstance(arg, int) and not isinstance(arg, bool)
            and 0 <= arg <= size)


def _handler_regions(module: BytecodeModule) -> list[dict[str, Any]]:
    instructions = module.code.instructions
    size = len(instructions)
    regions = []
    for index, instruction in enumerate(instructions):
        if instruction.op != 'PUSH_HANDLER':
            continue
        arg = instruction.arg
        if not isinstance(arg, dict):
            return []
        if arg.get('finally') is not None:
            return []
        catch_type = arg.get('catch_type')
        if catch_type is not None and not isinstance(catch_type, str):
            return []
        catch = arg.get('catch')
        end = arg.get('end')
        name = arg.get('name')
        if name is not None and not isinstance(name, str):
            return []
        if not (_valid_jump(catch, size) and _valid_jump(end, size)
                and index < catch <= end):
            return []
        # find matching POP_HANDLER at same nesting depth
        depth = 0
        pop = None
        for pos in range(index + 1, catch):
            op = instructions[pos].op
            if op == 'PUSH_HANDLER':
                depth += 1
            elif op == 'POP_HANDLER':
                if depth == 0:
                    pop = pos
                    break
                depth -= 1
        if pop is None:
            return []
        regions.append({'push': index, 'pop': pop, 'catch': catch, 'end': end,
                        'name': name, 'catch_type': arg.get('catch_type')})
    return regions


def _supported(module: BytecodeModule) -> bool:
    if module.functions:
        return False
    instructions = module.code.instructions
    size = len(instructions)
    for index, instruction in enumerate(instructions):
        if instruction.op not in _ALLOWED_OPS:
            return False
        if instruction.op == 'CONST' and not _valid_constant_index(
                module.constants, instruction.arg):
            return False
        if instruction.op in ('JUMP', 'JUMP_IF_FALSE') and not _valid_jump(
                instruction.arg, size):
            return False
        if instruction.op == 'PUSH_HANDLER':
            arg = instruction.arg
            if not isinstance(arg, dict):
                return False
            if arg.get('finally') is not None:
                return False
            ct = arg.get('catch_type')
            if ct is not None and not isinstance(ct, str):
                return False
            if not (_valid_jump(arg.get('catch'), size)
                    and _valid_jump(arg.get('end'), size)):
                return False
        if instruction.op == 'POP_HANDLER' and instruction.arg is not None:
            return False
    regions = _handler_regions(module)
    if not regions:
        # allow no-handler modules? no, this prototype is for handlers
        # but keep consistent: only if there are handler ops
        has_handler = any(i.op in _HANDLER_OPS for i in instructions)
        return False if has_handler else False
    # ensure every handler op is inside/part of a recognized region structure
    # and RAISEs are string constants (CONST str + RAISE)
    for index, instruction in enumerate(instructions):
        if instruction.op == 'RAISE':
            if index < 1 or instructions[index - 1].op != 'CONST':
                return False
            c = module.constants[instructions[index - 1].arg]
            if not isinstance(c, str):
                return False
    return True


def _lower(module: BytecodeModule) -> _NestedHandlerArtifact:
    if not _supported(module):
        digest = hashlib.sha256(
            f'{module.source_name}:{_FORMAT}:unsupported'.encode('utf-8')
        ).hexdigest()
        return _NestedHandlerArtifact(module.source_name, _FORMAT, (), (), digest, False)
    instructions = []
    constants = []
    for value in module.constants:
        encoded = _encode_constant(value)
        if encoded is None:
            return _NestedHandlerArtifact(module.source_name, _FORMAT, (), (),
                                          hashlib.sha256(b'bad').hexdigest(), False)
        constants.append(encoded)
    for instruction in module.code.instructions:
        if instruction.op == 'CONST':
            arg = _encode_constant(module.constants[instruction.arg])
        else:
            arg = instruction.arg
        instructions.append(NativeInstruction(instruction.op, arg, instruction.line))
    ir = tuple(instructions)
    encoded_constants = tuple(constants)
    digest = hashlib.sha256(json.dumps({
        'format': _FORMAT, 'source_name': module.source_name,
        'instructions': [i.to_dict() for i in ir],
        'constants': list(encoded_constants),
    }, sort_keys=True).encode('utf-8')).hexdigest()
    return _NestedHandlerArtifact(module.source_name, _FORMAT, ir, encoded_constants, digest, True)


def _execute(artifact: _NestedHandlerArtifact, frame: _NativeFrame,
             state: dict[str, Any], max_instructions: int,
             emit: Callable[[Any], Any]) -> None:
    from .vm import VMError
    if not artifact.supported:
        raise NativeError('unsupported nested-handler prototype artifact')
    count = len(artifact.instructions)
    while not frame.halted and frame.ip < count:
        if frame.steps >= max_instructions:
            raise VMError('VM instruction limit exceeded')
        frame.steps += 1
        instruction = artifact.instructions[frame.ip]
        op = instruction.op
        if op == 'CONST':
            frame.stack.append(_decode_constant(instruction.arg))
        elif op == 'NULL':
            frame.stack.append(None)
        elif op == 'TRUE':
            frame.stack.append(True)
        elif op == 'FALSE':
            frame.stack.append(False)
        elif op == 'LOAD':
            if instruction.arg not in frame.env:
                raise VMError(
                    f"Undefined variable '{instruction.arg}' at line {instruction.line}")
            frame.stack.append(frame.env[instruction.arg])
        elif op == 'STORE':
            frame.env[instruction.arg] = frame.stack.pop()
        elif op == 'POP':
            frame.stack.pop()
        elif op == 'PRINT':
            emit(frame.stack.pop())
        elif op in BINARY_OPS:
            right = frame.stack.pop()
            left = frame.stack.pop()
            frame.stack.append(_binary(op, left, right))
        elif op == 'NEG':
            frame.stack.append(-frame.stack.pop())
        elif op == 'NOT':
            frame.stack.append(not bool(frame.stack.pop()))
        elif op == 'JUMP':
            frame.ip = instruction.arg
            continue
        elif op == 'JUMP_IF_FALSE':
            if not bool(frame.stack.pop()):
                frame.ip = instruction.arg
                continue
        elif op == 'PUSH_HANDLER':
            arg = instruction.arg
            state['handlers'].append(_Handler(
                catch=arg['catch'], end=arg['end'], name=arg.get('name'),
                catch_type=arg.get('catch_type'), stack_size=len(frame.stack)))
        elif op == 'POP_HANDLER':
            if state['handlers']:
                state['handlers'].pop()
        elif op == 'RAISE':
            if not frame.stack:
                raise VMError('Stack underflow')
            raw = frame.stack.pop()
            record = error_value_from_raw(raw)
            if not record.get('source'):
                record['source'] = artifact.source_name or '<input>'
            if record.get('line') is None:
                record['line'] = instruction.line
            state['raised'] += 1
            handled = False
            while state['handlers']:
                handler = state['handlers'].pop()
                del frame.stack[handler.stack_size:]
                if not matches_error(record, handler.catch_type):
                    continue
                if handler.name is not None:
                    frame.env[handler.name] = record
                state['caught'] += 1
                frame.ip = handler.catch
                handled = True
                break
            if not handled:
                raise NativeError('uncaught throw outside the prototype')
            continue
        elif op == 'HALT':
            frame.halted = True
        else:
            raise NativeError(f'unsupported nested-handler prototype op: {op}')
        frame.ip += 1


def _run(module: BytecodeModule, output=None,
         max_instructions: int = MAX_NATIVE_INSTRUCTIONS) -> dict[str, Any]:
    artifact = _lower(module)
    state = {'handlers': [], 'raised': 0, 'caught': 0}
    if not artifact.supported:
        return {'supported': False, 'output': [], 'result': None,
                'error': 'unsupported-nested-handler-prototype',
                'artifact': artifact.to_dict(), 'handlers_open': 0,
                'thrown': 0, 'caught': 0}
    emitted = [] if output is None else output
    frame = _NativeFrame({})
    try:
        _execute(artifact, frame, state, max_instructions, emitted.append)
        result = frame.stack[-1] if frame.stack else None
    except Exception as exc:
        return {'supported': True, 'output': emitted, 'result': None,
                'error': f'{type(exc).__name__}: {exc}',
                'artifact': artifact.to_dict(),
                'handlers_open': len(state['handlers']),
                'thrown': state['raised'], 'caught': state['caught']}
    return {'supported': True, 'output': emitted, 'result': result,
            'artifact': artifact.to_dict(),
            'handlers_open': len(state['handlers']),
            'thrown': state['raised'], 'caught': state['caught']}


def _standard_run(module: BytecodeModule) -> dict[str, Any]:
    from .vm import VirtualMachine
    output: list[Any] = []
    machine = VirtualMachine(output.append, max_instructions=MAX_NATIVE_INSTRUCTIONS)
    try:
        result = machine.run(module)
    except Exception as exc:
        return {'output': output, 'result': None, 'error': f'{type(exc).__name__}: {exc}',
                'instructions': machine.instructions}
    return {'output': output, 'result': result, 'instructions': machine.instructions}


def _norm(value: Any) -> Any:
    if isinstance(value, dict):
        # Normalize ErrorValue-like dicts for parity; ignore volatile frames.
        if 'kind' in value and 'message' in value:
            return {k: _norm(v) for k, v in value.items() if k != 'frames'}
        return {k: _norm(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_norm(v) for v in value]
    return value


def _verify(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    artifact = _lower(module)
    candidate = _run(module, max_instructions=kwargs.get(
        'max_instructions', MAX_NATIVE_INSTRUCTIONS))
    if not artifact.supported:
        return {
            'ok': False, 'format': _FORMAT, 'artifact_digest': artifact.digest,
            'public_native_supported': native_supported(module),
            'public_native_format': NATIVE_FORMAT,
            'baseline': None, 'candidate': candidate,
            'output_match': False, 'result_match': False, 'cleanup_ok': False,
        }
    baseline = _standard_run(module)
    output_match = _norm(baseline['output']) == _norm(candidate['output'])
    result_match = _norm(baseline['result']) == _norm(candidate['result'])
    cleanup_ok = candidate['handlers_open'] == 0
    baseline_err = baseline.get('error')
    candidate_err = candidate.get('error')
    err_match = (baseline_err is None) == (candidate_err is None)
    ok = err_match and output_match and result_match and cleanup_ok
    return {
        'ok': ok, 'format': _FORMAT, 'artifact_digest': artifact.digest,
        'public_native_supported': native_supported(module),
        'public_native_format': NATIVE_FORMAT,
        'baseline': baseline, 'candidate': candidate,
        'output_match': output_match, 'result_match': result_match,
        'cleanup_ok': cleanup_ok,
    }


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k == 'frames':
                out[k] = _json_safe(v)
            elif k == 'locals' and isinstance(v, dict):
                out[k] = {lk: _json_safe(lv) for lk, lv in v.items() if not callable(lv)}
            else:
                out[k] = _json_safe(v)
        return out
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if callable(value) and not isinstance(value, type):
        return repr(value)
    try:
        json.dumps(value)
        return value
    except Exception:
        return repr(value)


def _report(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    artifact = _lower(module)
    parity = _verify(module, **kwargs)
    return _json_safe({
        'status': 'PASS' if parity['ok'] else 'FAIL',
        'format': _FORMAT,
        'private_prototype': True,
        'prototype_supported': artifact.supported,
        'artifact_digest': artifact.digest,
        'public_native_supported': native_supported(module),
        'public_native_format': NATIVE_FORMAT,
        'parity': parity,
        'ga_status': 'NO-GO',
        'r3b_complete': False,
        'policy': ('private nested-handler prototype; no native binary; '
                   'not wired into the public native path as a separate C artifact'),
    })
