"""Private R3b-12 finally/handler-cleanup lowering prototype.

This module is private: it is not in the public API snapshot, analysis
namespaces, or the public native backend. It prototypes module-level
string-constant ``RAISE`` with ``PUSH_HANDLER``/``POP_HANDLER`` control flow
that includes a ``finally`` target, matching current VM behavior. It supports
try/finally and try/catch/finally where catch is untyped and optionally binds a
name. It does not model typed dispatch, structured error field reads, nested
handlers, rethrow, exceptional scope unwinding, or finally execution for
uncaught throws (current VM skips finally-only handlers on uncaught throw).

It produces no native binary and does not complete R3b. No evidence, approval,
or GA claim is created here.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Callable

from .bytecode import BytecodeModule
from .error_values import error_value_from_raw
from .native_backend import (
    BINARY_OPS,
    MAX_NATIVE_INSTRUCTIONS,
    NATIVE_FORMAT,
    NATIVE_OPS,
    NativeError,
    NativeInstruction,
    _NativeFrame,
    _binary,
    _decode_constant,
    _encode_constant,
    _standard_run,
    native_supported,
)

_FORMAT = 'pea-native-finally-prototype-v1'
_THROW_OPS = ('PUSH_HANDLER', 'POP_HANDLER', 'RAISE')
_ALLOWED_OPS = frozenset(NATIVE_OPS) | frozenset(_THROW_OPS)


@dataclass(frozen=True)
class _FinallyArtifact:
    """A private IR artifact for finally/handler-cleanup programs."""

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
    catch: int | None
    finally_ip: int | None
    end: int
    name: str | None
    stack_size: int


def _valid_constant_index(constants: list[Any], arg: Any) -> bool:
    return (isinstance(arg, int) and not isinstance(arg, bool)
            and 0 <= arg < len(constants))


def _valid_jump(arg: Any, size: int) -> bool:
    return (isinstance(arg, int) and not isinstance(arg, bool)
            and 0 <= arg <= size)


def _handler_regions(module: BytecodeModule) -> list[dict[str, Any]]:
    """Return handler spans for plain/finally catch handlers."""

    instructions = module.code.instructions
    size = len(instructions)
    regions: list[dict[str, Any]] = []
    for index, instruction in enumerate(instructions):
        if instruction.op != 'PUSH_HANDLER':
            continue
        arg = instruction.arg
        if not isinstance(arg, dict):
            return []
        if arg.get('catch_type') is not None:
            return []
        catch = arg.get('catch')
        finally_ip = arg.get('finally')
        end = arg.get('end')
        name = arg.get('name')
        if finally_ip is None:
            return []
        if not _valid_jump(finally_ip, size) or not _valid_jump(end, size):
            return []
        if catch is not None:
            if not _valid_jump(catch, size):
                return []
            if name is not None and (not isinstance(name, str) or not name):
                return []
            if not (index < catch <= end):
                return []
        else:
            if name is not None:
                return []
        if not (index < finally_ip <= end):
            return []
        pop = next((position for position in range(index + 1, min(
            catch if catch is not None else finally_ip,
            finally_ip)) if instructions[position].op == 'POP_HANDLER'), None)
        if pop is None:
            # try/finally normal path has POP_HANDLER before finally
            pop = next((position for position in range(index + 1, finally_ip)
                        if instructions[position].op == 'POP_HANDLER'), None)
        if pop is None:
            return []
        regions.append({
            'push': index, 'pop': pop, 'catch': catch,
            'finally': finally_ip, 'end': end, 'name': name,
        })
    for first_index, first in enumerate(regions):
        for second in regions[first_index + 1:]:
            if first['push'] < second['end'] and second['push'] < first['end']:
                return []
    return regions


def _supported(module: BytecodeModule) -> bool:
    """Return whether *module* fits the private finally prototype."""

    if module.functions:
        return False
    instructions = module.code.instructions
    size = len(instructions)
    for instruction in instructions:
        if instruction.op not in _ALLOWED_OPS:
            return False
        if instruction.op == 'CONST' and not _valid_constant_index(
                module.constants, instruction.arg):
            return False
        if instruction.op in ('JUMP', 'JUMP_IF_FALSE') and not _valid_jump(
                instruction.arg, size):
            return False
    if not all(_encode_constant(value) is not None
               for value in module.constants):
        return False
    regions = _handler_regions(module)
    if not regions:
        return False
    raise_positions = [index for index, instruction in enumerate(instructions)
                       if instruction.op == 'RAISE']
    # Allow try/finally with no raise (normal cleanup) and with raise.
    for position in raise_positions:
        in_try = any(region['push'] < position < region['pop']
                     for region in regions)
        if not in_try:
            return False
        previous = instructions[position - 1] if position else None
        if previous is None or previous.op != 'CONST':
            return False
        if not _valid_constant_index(module.constants, previous.arg):
            return False
        if not isinstance(module.constants[previous.arg], str):
            return False
    return True


def _digest(source_name: str, instructions: tuple[NativeInstruction, ...],
            constants: tuple[dict[str, Any], ...]) -> str:
    payload = {
        'format': _FORMAT,
        'source_name': source_name,
        'instructions': [item.to_dict() for item in instructions],
        'constants': list(constants),
    }
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(',', ':'), default=str,
    ).encode('utf-8')).hexdigest()


def _lower(module: BytecodeModule) -> _FinallyArtifact:
    """Lower *module* to the private finally IR, or fail closed."""

    if not _supported(module):
        return _FinallyArtifact(
            source_name=module.source_name, format=_FORMAT,
            instructions=(), constants=(),
            digest=_digest(module.source_name, (), ()), supported=False,
        )
    constants = tuple(_encode_constant(value) for value in module.constants)
    instructions: list[NativeInstruction] = []
    for instruction in module.code.instructions:
        op = instruction.op
        if op == 'CONST':
            arg: Any = _encode_constant(module.constants[instruction.arg])
        elif op in ('LOAD', 'STORE'):
            arg = str(instruction.arg)
        elif op in ('JUMP', 'JUMP_IF_FALSE'):
            arg = int(instruction.arg)
        elif op == 'PUSH_HANDLER':
            lowered = {
                'catch': instruction.arg.get('catch'),
                'finally': int(instruction.arg['finally']),
                'end': int(instruction.arg['end']),
                'name': instruction.arg.get('name'),
            }
            if lowered['catch'] is not None:
                lowered['catch'] = int(lowered['catch'])
            arg = lowered
        else:
            arg = None
        instructions.append(NativeInstruction(op, arg, instruction.line))
    ir = tuple(instructions)
    return _FinallyArtifact(
        source_name=module.source_name, format=_FORMAT, instructions=ir,
        constants=constants,
        digest=_digest(module.source_name, ir, constants), supported=True,
    )


def _execute(artifact: _FinallyArtifact, frame: _NativeFrame,
             state: dict[str, Any], max_instructions: int,
             emit: Callable[[Any], Any]) -> None:
    """Execute private finally IR against Python values for parity checks."""

    from .vm import VMError

    if not artifact.supported:
        raise NativeError('unsupported finally prototype artifact')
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
            state['handlers'].append(_Handler(
                instruction.arg.get('catch'),
                instruction.arg.get('finally'),
                instruction.arg['end'],
                instruction.arg.get('name'),
                len(frame.stack)))
        elif op == 'POP_HANDLER':
            if state['handlers']:
                state['handlers'].pop()
        elif op == 'RAISE':
            if not frame.stack:
                raise VMError('Stack underflow')
            raw = frame.stack.pop()
            if not isinstance(raw, str):
                raise NativeError('only string constants can be thrown here')
            record = error_value_from_raw(raw)
            if not record.get('source'):
                record['source'] = artifact.source_name or '<input>'
            if record.get('line') is None:
                record['line'] = instruction.line
            if record.get('frames') is None:
                record['frames'] = None
            state['records'].append(record)
            state['raised'] += 1
            handled = False
            while state['handlers']:
                handler = state['handlers'].pop()
                del frame.stack[handler.stack_size:]
                if handler.catch is not None:
                    state['caught'] += 1
                    if handler.name:
                        frame.env[handler.name] = record
                    frame.ip = handler.catch
                    handled = True
                    break
                # finally-only handler: match current VM behavior (no finally run).
            if handled:
                continue
            raise NativeError('uncaught throw outside the prototype')
        elif op == 'HALT':
            frame.halted = True
        else:
            raise NativeError(f'unsupported finally prototype op: {op}')
        frame.ip += 1


def _run(module: BytecodeModule, output=None,
         max_instructions: int = MAX_NATIVE_INSTRUCTIONS) -> dict[str, Any]:
    """Run only the private native-lowering module; never called by the public runtime."""

    artifact = _lower(module)
    state = {'handlers': [], 'records': [], 'raised': 0, 'caught': 0}
    if not artifact.supported:
        return {'supported': False, 'output': [], 'result': None,
                'error': 'unsupported-finally-prototype',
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


def _norm(value: Any) -> Any:
    """Normalize ErrorValue-like outputs for deterministic parity checks."""

    from .errors import ErrorValue

    if isinstance(value, ErrorValue):
        return {
            '__type__': 'ErrorValue',
            'kind': value.get('kind'),
            'message': value.get('message'),
            'code': value.get('code'),
            'schema': value.get('schema'),
            'trace': value.get('trace'),
        }
    if isinstance(value, list):
        return [_norm(item) for item in value]
    if isinstance(value, dict):
        return {k: _norm(v) for k, v in value.items()}
    return value


def _verify(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    """Require identical VM/prototype output, result, and handler cleanup."""

    artifact = _lower(module)
    candidate = _run(module, max_instructions=kwargs.get(
        'max_instructions', MAX_NATIVE_INSTRUCTIONS))
    if not artifact.supported:
        return {
            'ok': False,
            'format': _FORMAT,
            'artifact_digest': artifact.digest,
            'public_native_supported': native_supported(module),
            'public_native_format': NATIVE_FORMAT,
            'baseline': None,
            'candidate': candidate,
            'output_match': False,
            'result_match': False,
            'cleanup_ok': False,
        }
    baseline = _standard_run(module)
    output_match = _norm(baseline['output']) == _norm(candidate['output'])
    result_match = baseline['result'] == candidate['result']
    cleanup_ok = candidate['handlers_open'] == 0
    ok = ('error' not in candidate and output_match and result_match
          and cleanup_ok)
    return {
        'ok': ok,
        'format': _FORMAT,
        'artifact_digest': artifact.digest,
        'public_native_supported': native_supported(module),
        'public_native_format': NATIVE_FORMAT,
        'baseline': baseline,
        'candidate': candidate,
        'output_match': output_match,
        'result_match': result_match,
        'cleanup_ok': cleanup_ok,
    }


def _report(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    """Return a deterministic, explicitly private R3b-12 report."""

    artifact = _lower(module)
    parity = _verify(module, **kwargs)
    return {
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
        'policy': ('private finally/handler-cleanup prototype; no native '
                   'binary; not wired into the public native path'),
    }
