"""Private R3b-4 iterator/for-loop lowering prototype.

This module is private: it is not in the public API snapshot, analysis
namespaces, or the public native backend. It prototypes ``ITER``,
``ITER_NEXT``, and ``CLOSE_ITER`` against the standard VM, including list, dict,
and ASCII string sources plus ``break`` and ``continue`` cleanup. It produces no
native binary and does not complete R3b. No evidence, approval, or GA claim is
created here.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Callable

from .bytecode import BytecodeModule
from .iterators import (
    ITER_EXHAUSTED,
    close_iterator,
    iterator_next,
    make_iterator,
)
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

_FORMAT = 'pea-native-iterator-prototype-v1'
_ITERATOR_OPS = ('ITER', 'ITER_NEXT', 'CLOSE_ITER')
_COLLECTION_OPS = ('LIST', 'DICT', 'GET_INDEX')
_ALLOWED_OPS = frozenset(NATIVE_OPS) | frozenset(_ITERATOR_OPS) | frozenset(
    _COLLECTION_OPS)
_MAX_LIST_ITEMS = 64
_MAX_DICT_PAIRS = 32


@dataclass(frozen=True)
class _IteratorArtifact:
    """A private IR artifact for iterator/for-loop programs."""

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


def _valid_constant_index(constants: list[Any], arg: Any) -> bool:
    return (isinstance(arg, int) and not isinstance(arg, bool)
            and 0 <= arg < len(constants))


def _valid_iterator_arg(arg: Any, size: int) -> bool:
    if not isinstance(arg, dict) or set(arg) != {'name', 'end'}:
        return False
    name = arg.get('name')
    end = arg.get('end')
    return (isinstance(name, str) and bool(name)
            and isinstance(end, int) and not isinstance(end, bool)
            and 0 <= end <= size)


def _supported(module: BytecodeModule) -> bool:
    """Return whether *module* fits the private iterator prototype."""

    if module.functions:
        return False
    size = len(module.code.instructions)
    saw_iterator = False
    for instruction in module.code.instructions:
        op = instruction.op
        if op not in _ALLOWED_OPS:
            return False
        if op in _ITERATOR_OPS:
            saw_iterator = True
        if op == 'CONST' and not _valid_constant_index(
                module.constants, instruction.arg):
            return False
        if op == 'ITER_NEXT' and not _valid_iterator_arg(instruction.arg, size):
            return False
        if op in ('JUMP', 'JUMP_IF_FALSE') and not _valid_jump(
                instruction.arg, size):
            return False
        if op == 'LIST':
            if (not isinstance(instruction.arg, int)
                    or isinstance(instruction.arg, bool)
                    or not 0 <= instruction.arg <= _MAX_LIST_ITEMS):
                return False
        if op == 'DICT':
            if (not isinstance(instruction.arg, int)
                    or isinstance(instruction.arg, bool)
                    or not 0 <= instruction.arg <= _MAX_DICT_PAIRS):
                return False
    if not saw_iterator:
        return False
    for value in module.constants:
        encoded = _encode_constant(value)
        if encoded is None:
            return False
        if isinstance(value, str) and not value.isascii():
            return False
    return True


def _valid_jump(arg: Any, size: int) -> bool:
    return (isinstance(arg, int) and not isinstance(arg, bool)
            and 0 <= arg <= size)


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


def _lower(module: BytecodeModule) -> _IteratorArtifact:
    """Lower *module* to the private iterator IR, or fail closed."""

    if not _supported(module):
        return _IteratorArtifact(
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
        elif op in ('JUMP', 'JUMP_IF_FALSE', 'LIST', 'DICT'):
            arg = int(instruction.arg)
        elif op == 'ITER_NEXT':
            arg = {
                'name': str(instruction.arg['name']),
                'end': int(instruction.arg['end']),
            }
        else:
            arg = None
        instructions.append(NativeInstruction(op, arg, instruction.line))
    ir = tuple(instructions)
    return _IteratorArtifact(
        source_name=module.source_name, format=_FORMAT, instructions=ir,
        constants=constants,
        digest=_digest(module.source_name, ir, constants), supported=True,
    )


def _index(target: Any, key: Any, line: int) -> Any:
    from .vm import VMError

    if not isinstance(target, (list, dict)):
        raise NativeError(f'GET_INDEX requires a list or dict at line {line}')
    try:
        return target[key]
    except Exception as exc:
        raise VMError(str(exc)) from exc


def _close(value: Any, stats: dict[str, Any]) -> None:
    close_iterator(value)
    if value not in stats['closed_objects']:
        stats['closed_objects'].add(value)
        stats['closed'] += 1


def _execute(artifact: _IteratorArtifact, frame: _NativeFrame,
             stats: dict[str, Any], max_instructions: int,
             emit: Callable[[Any], Any]) -> None:
    """Execute private iterator IR against Python values for parity checks."""

    from .vm import VMError

    if not artifact.supported:
        raise NativeError('unsupported iterator prototype artifact')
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
        elif op == 'LIST':
            size = instruction.arg
            if size < 0 or size > _MAX_LIST_ITEMS or len(frame.stack) < size:
                raise NativeError(f'invalid LIST size at line {instruction.line}')
            values = frame.stack[-size:] if size else []
            if size:
                del frame.stack[-size:]
            frame.stack.append(values)
        elif op == 'DICT':
            pairs = instruction.arg
            if (pairs < 0 or pairs > _MAX_DICT_PAIRS
                    or len(frame.stack) < pairs * 2):
                raise NativeError(f'invalid DICT size at line {instruction.line}')
            items = [frame.stack.pop() for _ in range(pairs * 2)][::-1]
            try:
                frame.stack.append({
                    items[index]: items[index + 1]
                    for index in range(0, len(items), 2)
                })
            except Exception as exc:
                raise VMError(str(exc)) from exc
        elif op == 'GET_INDEX':
            key = frame.stack.pop()
            target = frame.stack.pop()
            frame.stack.append(_index(target, key, instruction.line))
        elif op == 'ITER':
            if not frame.stack:
                raise VMError('Iterator stack underflow')
            frame.stack.append(make_iterator(frame.stack.pop()))
            stats['created'] += 1
        elif op == 'ITER_NEXT':
            if not frame.stack:
                raise VMError('Iterator stack underflow')
            value = iterator_next(frame.stack[-1], ITER_EXHAUSTED)
            if value is ITER_EXHAUSTED:
                _close(frame.stack.pop(), stats)
                frame.ip = instruction.arg['end']
                continue
            frame.env[instruction.arg['name']] = value
        elif op == 'CLOSE_ITER':
            if not frame.stack:
                raise VMError('Iterator stack underflow')
            _close(frame.stack.pop(), stats)
        elif op == 'HALT':
            frame.halted = True
        else:
            raise NativeError(f'unsupported iterator prototype op: {op}')
        frame.ip += 1


def _run(module: BytecodeModule, output=None,
         max_instructions: int = MAX_NATIVE_INSTRUCTIONS) -> dict[str, Any]:
    """Run only the private native-lowering module; never called by the public runtime."""

    artifact = _lower(module)
    if not artifact.supported:
        return {'supported': False, 'output': [], 'result': None,
                'error': 'unsupported-iterator-prototype',
                'artifact': artifact.to_dict(), 'iterators_created': 0,
                'iterators_closed': 0, 'iterators_open': 0}
    emitted = [] if output is None else output
    frame = _NativeFrame({})
    stats = {'created': 0, 'closed': 0, 'closed_objects': set()}
    try:
        _execute(artifact, frame, stats, max_instructions, emitted.append)
        result = frame.stack[-1] if frame.stack else None
    except Exception as exc:
        return {'supported': True, 'output': emitted, 'result': None,
                'error': f'{type(exc).__name__}: {exc}',
                'artifact': artifact.to_dict(),
                'iterators_created': stats['created'],
                'iterators_closed': stats['closed'],
                'iterators_open': stats['created'] - stats['closed']}
    return {'supported': True, 'output': emitted, 'result': result,
            'artifact': artifact.to_dict(),
            'iterators_created': stats['created'],
            'iterators_closed': stats['closed'],
            'iterators_open': stats['created'] - stats['closed']}


def _verify(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    """Require identical VM/prototype output, result, and iterator cleanup."""

    baseline = _standard_run(module)
    candidate = _run(module, max_instructions=kwargs.get(
        'max_instructions', MAX_NATIVE_INSTRUCTIONS))
    artifact = candidate['artifact']
    output_match = baseline['output'] == candidate['output']
    result_match = baseline['result'] == candidate['result']
    cleanup_ok = candidate['iterators_open'] == 0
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
    """Return a deterministic, explicitly private R3b-4 report."""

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
        'policy': 'private semantics prototype; no native binary; not wired into the public native path',
    }
