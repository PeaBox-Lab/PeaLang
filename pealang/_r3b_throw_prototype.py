"""Private R3b-5 string-throw/catch lowering prototype.

This module is private: it is not in the public API snapshot, analysis
namespaces, or the public native backend. It prototypes module-level
string-constant ``RAISE`` with untyped, unbound ``PUSH_HANDLER``/``POP_HANDLER``
catch control flow against the standard VM. It does not model structured error
values in catch bindings, typed dispatch, finally blocks, nested handlers, or
resource unwinding. It produces no native binary and does not complete R3b. No
evidence, approval, or GA claim is created here.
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

_FORMAT = 'pea-native-throw-prototype-v1'
_THROW_OPS = ('PUSH_HANDLER', 'POP_HANDLER', 'RAISE')
_ALLOWED_OPS = frozenset(NATIVE_OPS) | frozenset(_THROW_OPS)


@dataclass(frozen=True)
class _ThrowArtifact:
    """A private IR artifact for string-throw/catch programs."""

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
    stack_size: int


def _valid_constant_index(constants: list[Any], arg: Any) -> bool:
    return (isinstance(arg, int) and not isinstance(arg, bool)
            and 0 <= arg < len(constants))


def _valid_jump(arg: Any, size: int) -> bool:
    return (isinstance(arg, int) and not isinstance(arg, bool)
            and 0 <= arg <= size)


def _handler_regions(module: BytecodeModule) -> list[tuple[int, int, int, int]]:
    """Return ``(push, pop, catch, end)`` spans for plain catch handlers."""

    instructions = module.code.instructions
    size = len(instructions)
    regions: list[tuple[int, int, int, int]] = []
    for index, instruction in enumerate(instructions):
        if instruction.op != 'PUSH_HANDLER':
            continue
        arg = instruction.arg
        if not isinstance(arg, dict):
            return []
        if arg.get('finally') is not None or arg.get('name') is not None \
                or arg.get('catch_type') is not None:
            return []
        catch = arg.get('catch')
        end = arg.get('end')
        if not (_valid_jump(catch, size) and _valid_jump(end, size)
                and index < catch <= end):
            return []
        pop = next((position for position in range(index + 1, catch)
                    if instructions[position].op == 'POP_HANDLER'), None)
        if pop is None:
            return []
        regions.append((index, pop, catch, end))
    for first_index, first in enumerate(regions):
        for second in regions[first_index + 1:]:
            if first[0] < second[3] and second[0] < first[3]:
                return []
    return regions


def _supported(module: BytecodeModule) -> bool:
    """Return whether *module* fits the private string-throw prototype."""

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
    if not raise_positions:
        return False
    for position in raise_positions:
        in_try = any(push < position < pop
                     for push, pop, _, _ in regions)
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


def _lower(module: BytecodeModule) -> _ThrowArtifact:
    """Lower *module* to the private throw IR, or fail closed."""

    if not _supported(module):
        return _ThrowArtifact(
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
            arg = {
                'catch': int(instruction.arg['catch']),
                'end': int(instruction.arg['end']),
            }
        else:
            arg = None
        instructions.append(NativeInstruction(op, arg, instruction.line))
    ir = tuple(instructions)
    return _ThrowArtifact(
        source_name=module.source_name, format=_FORMAT, instructions=ir,
        constants=constants,
        digest=_digest(module.source_name, ir, constants), supported=True,
    )


def _execute(artifact: _ThrowArtifact, frame: _NativeFrame,
             state: dict[str, Any], max_instructions: int,
             emit: Callable[[Any], Any]) -> None:
    """Execute private throw IR against Python values for parity checks."""

    from .vm import VMError

    if not artifact.supported:
        raise NativeError('unsupported throw prototype artifact')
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
                instruction.arg['catch'], instruction.arg['end'],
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
            state['records'].append(error_value_from_raw(raw))
            state['raised'] += 1
            if not state['handlers']:
                raise NativeError('uncaught throw outside the prototype')
            handler = state['handlers'].pop()
            del frame.stack[handler.stack_size:]
            state['caught'] += 1
            frame.ip = handler.catch
            continue
        elif op == 'HALT':
            frame.halted = True
        else:
            raise NativeError(f'unsupported throw prototype op: {op}')
        frame.ip += 1


def _run(module: BytecodeModule, output=None,
         max_instructions: int = MAX_NATIVE_INSTRUCTIONS) -> dict[str, Any]:
    """Run only the private native-lowering module; never called by the public runtime."""

    artifact = _lower(module)
    state = {'handlers': [], 'records': [], 'raised': 0, 'caught': 0}
    if not artifact.supported:
        return {'supported': False, 'output': [], 'result': None,
                'error': 'unsupported-throw-prototype',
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


def _verify(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    """Require identical VM/prototype output, result, and handler cleanup."""

    baseline = _standard_run(module)
    candidate = _run(module, max_instructions=kwargs.get(
        'max_instructions', MAX_NATIVE_INSTRUCTIONS))
    artifact = candidate['artifact']
    output_match = baseline['output'] == candidate['output']
    result_match = baseline['result'] == candidate['result']
    cleanup_ok = (candidate['handlers_open'] == 0
                  and candidate['thrown'] == candidate['caught'])
    ok = ('error' not in candidate and output_match and result_match
          and cleanup_ok)
    return {
        'ok': ok,
        'format': _FORMAT,
        'artifact_digest': artifact['digest'],
        'public_native_supported': native_supported(module),
        'public_native_format': NATIVE_FORMAT,
        'baseline': baseline,
        'candidate': candidate,
        'output_match': output_match,
        'result_match': result_match,
        'cleanup_ok': cleanup_ok,
    }


def _report(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    """Return a deterministic, explicitly private R3b-5 report."""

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
        'policy': 'private string-throw/catch prototype; no native binary; not wired into the public native path',
    }
