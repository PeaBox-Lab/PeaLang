"""Private R3b-13 rethrow/caught-error prototype.

This module is private: it is not in the public API snapshot, analysis
namespaces, or the public native backend. It extends the R3b-13
structured-error/catch shape to allow rethrowing the caught bound name inside a
catch body (``LOAD e; RAISE``). It checks real VM parity for output, result, and
handler cleanup. It produces no native binary and does not complete R3b. No
evidence, approval, or GA claim is created here.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Callable

from .bytecode import BytecodeModule
from .error_values import (
    build_error,
    error_value_from_raw,
    matches_error,
)
from .exceptions import EXCEPTION_TYPES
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

_FORMAT = 'pea-native-rethrow-prototype-v1'
_THROW_OPS = ('PUSH_HANDLER', 'POP_HANDLER', 'RAISE')
_ALLOWED_OPS = (frozenset(NATIVE_OPS) | frozenset(_THROW_OPS)
                | frozenset({'CALL', 'GET_INDEX'}))
_STABLE_FIELDS = frozenset({'schema', 'kind', 'message', 'code', 'trace'})
_CAUSE_FIELDS = frozenset({'schema', 'kind', 'message', 'code', 'trace'})
_ERROR = object()


@dataclass(frozen=True)
class _RethrowArtifact:
    """A private IR artifact for structured-error programs."""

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
    name: str
    catch_type: str | None
    stack_size: int


def _valid_constant_index(constants: list[Any], arg: Any) -> bool:
    return (isinstance(arg, int) and not isinstance(arg, bool)
            and 0 <= arg < len(constants))


def _valid_jump(arg: Any, size: int) -> bool:
    return (isinstance(arg, int) and not isinstance(arg, bool)
            and 0 <= arg <= size)


def _valid_shape(shape: dict[str, Any]) -> bool:
    if shape['kind'] not in EXCEPTION_TYPES or not isinstance(shape['message'], str):
        return False
    if shape['code'] is not None and not isinstance(shape['code'], str):
        return False
    cause = shape['cause']
    if cause is not None:
        if cause['cause'] is not None:
            return False
        if not _valid_shape(cause):
            return False
    return True


def _parse_arg(instructions, constants, position: int, limit: int):
    if position >= limit:
        return None
    instruction = instructions[position]
    if instruction.op == 'CONST':
        if not _valid_constant_index(constants, instruction.arg):
            return None
        return ('const', constants[instruction.arg]), position + 1
    if instruction.op == 'LOAD' and instruction.arg == 'error':
        parsed = _parse_error_expr(instructions, constants, position, limit)
        if parsed is not None:
            return ('error', parsed['shape']), parsed['end']
    return None


def _parse_error_expr(instructions, constants, start: int, limit: int):
    """Parse one ``error(...)`` expression starting at *start*."""

    if start >= limit or instructions[start].op != 'LOAD' \
            or instructions[start].arg != 'error':
        return None
    args: list[Any] = []
    position = start + 1
    while position < limit:
        instruction = instructions[position]
        if instruction.op == 'CALL':
            count = instruction.arg
            if (not isinstance(count, int) or isinstance(count, bool)
                    or count not in (2, 3, 4) or count != len(args)):
                return None
            if any(kind != 'const' for kind, _ in args[:2]):
                return None
            shape = {
                'kind': args[0][1],
                'message': args[1][1],
                'code': args[2][1]
                if len(args) >= 3 and args[2][0] == 'const' else None,
                'cause': args[3][1]
                if len(args) >= 4 and args[3][0] == 'error' else None,
            }
            if len(args) >= 3 and args[2][0] != 'const':
                return None
            if len(args) >= 4 and args[3][0] != 'error':
                return None
            if not _valid_shape(shape):
                return None
            return {'shape': shape, 'start': start, 'end': position + 1}
        parsed = _parse_arg(instructions, constants, position, limit)
        if parsed is None:
            return None
        arg, position = parsed
        args.append(arg)
    return None


def _parse_error_call(instructions, constants, call_index: int):
    """Return ``{'shape', 'start', 'end'}`` for an ``error(...)`` call."""

    instruction = instructions[call_index]
    if instruction.op != 'CALL':
        return None
    for start in range(call_index - 1, -1, -1):
        candidate = instructions[start]
        if candidate.op != 'LOAD' or candidate.arg != 'error':
            continue
        parsed = _parse_error_expr(instructions, constants, start,
                                   call_index + 1)
        if parsed is not None and parsed['end'] == call_index + 1:
            return parsed
    return None


def _shape_to_record(shape: dict[str, Any]) -> dict[str, Any]:
    kwargs = {
        'kind': shape['kind'],
        'message': shape['message'],
        'code': shape['code'] or '',
    }
    if shape['cause'] is not None:
        kwargs['cause'] = _shape_to_record(shape['cause'])
    return build_error(**kwargs)


def _handler_regions(module: BytecodeModule) -> list[dict[str, Any]]:
    instructions = module.code.instructions
    size = len(instructions)
    regions: list[dict[str, Any]] = []
    for index, instruction in enumerate(instructions):
        if instruction.op != 'PUSH_HANDLER':
            continue
        arg = instruction.arg
        if not isinstance(arg, dict) or arg.get('finally') is not None:
            return []
        name = arg.get('name')
        catch_type = arg.get('catch_type')
        if (not isinstance(name, str) or not name or name == 'error'
                or (catch_type is not None and catch_type not in EXCEPTION_TYPES)):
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
        regions.append({
            'push': index, 'pop': pop, 'catch': catch, 'end': end,
            'name': name, 'catch_type': catch_type,
        })
    for first_index, first in enumerate(regions):
        for second in regions[first_index + 1:]:
            if first['push'] < second['end'] and second['push'] < first['end']:
                return []
    return regions


def _catch_body_ok(instructions, constants, name: str, catch: int,
                   end: int) -> bool:
    position = catch
    while position < end:
        if instructions[position].op != 'LOAD' \
                or instructions[position].arg != name:
            return False
        if position + 1 >= end:
            return False
        following = instructions[position + 1]
        if following.op == 'RAISE':
            position += 2
            continue
        if following.op == 'CONST' \
                and _valid_constant_index(constants, following.arg):
            field = constants[following.arg]
            if not isinstance(field, str):
                return False
            if position + 3 < end and field == 'cause' \
                    and instructions[position + 2].op == 'GET_INDEX' \
                    and instructions[position + 3].op == 'CONST' \
                    and _valid_constant_index(constants,
                                              instructions[position + 3].arg) \
                    and constants[instructions[position + 3].arg] \
                    in _CAUSE_FIELDS \
                    and position + 5 < end \
                    and instructions[position + 4].op == 'GET_INDEX' \
                    and instructions[position + 5].op == 'PRINT':
                position += 6
                continue
            if field in _STABLE_FIELDS and position + 3 < end \
                    and instructions[position + 2].op == 'GET_INDEX' \
                    and instructions[position + 3].op == 'PRINT':
                position += 4
                continue
            return False
        return False
    return True


def _supported(module: BytecodeModule) -> bool:
    """Return whether *module* fits the private rethrow prototype."""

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

    call_shapes = {}
    error_starts = set()
    for index, instruction in enumerate(instructions):
        if instruction.op != 'CALL':
            continue
        parsed = _parse_error_call(instructions, module.constants, index)
        if parsed is None:
            return False
        call_shapes[index] = parsed['shape']
        error_starts.add(parsed['start'])
    for index, instruction in enumerate(instructions):
        if instruction.op == 'LOAD' and instruction.arg == 'error' \
                and index not in error_starts:
            return False

    regions = _handler_regions(module)
    if not regions:
        return False
    rethrow_positions = set()
    for region in regions:
        if not _catch_body_ok(instructions, module.constants, region['name'],
                              region['catch'], region['end']):
            return False
        raises = [index for index in range(region['push'] + 1, region['pop'])
                  if instructions[index].op == 'RAISE']
        if len(raises) != 1:
            return False
        raise_index = raises[0]
        if raise_index - 1 not in call_shapes:
            return False
        record = _shape_to_record(call_shapes[raise_index - 1])
        if not matches_error(record, region['catch_type']):
            return False
        for index in range(region['catch'], region['end']):
            if instructions[index].op == 'RAISE':
                if index > 0 and instructions[index - 1].op == 'LOAD' \
                        and instructions[index - 1].arg == region['name']:
                    rethrow_positions.add(index)
                else:
                    return False
    all_raises = [index for index, instruction in enumerate(instructions)
                  if instruction.op == 'RAISE']
    covered = set()
    for region in regions:
        covered.update(range(region['push'] + 1, region['pop']))
    covered.update(rethrow_positions)
    if not all_raises or any(index not in covered for index in all_raises):
        return False
    for region in regions:
        if any(instructions[index].op == 'STORE'
               and instructions[index].arg == region['name']
               for index in range(region['push'], region['end'])):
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


def _lower(module: BytecodeModule) -> _RethrowArtifact:
    """Lower *module* to the private structured-error IR, or fail closed."""

    if not _supported(module):
        return _RethrowArtifact(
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
        elif op in ('JUMP', 'JUMP_IF_FALSE', 'CALL'):
            arg = int(instruction.arg)
        elif op == 'PUSH_HANDLER':
            arg = {
                'catch': int(instruction.arg['catch']),
                'end': int(instruction.arg['end']),
                'name': str(instruction.arg['name']),
                'catch_type': instruction.arg['catch_type'],
            }
        else:
            arg = None
        instructions.append(NativeInstruction(op, arg, instruction.line))
    ir = tuple(instructions)
    return _RethrowArtifact(
        source_name=module.source_name, format=_FORMAT, instructions=ir,
        constants=constants,
        digest=_digest(module.source_name, ir, constants), supported=True,
    )


def _execute(artifact: _RethrowArtifact, frame: _NativeFrame,
             state: dict[str, Any], max_instructions: int,
             emit: Callable[[Any], Any]) -> None:
    """Execute private structured-error IR against Python values."""

    from .vm import VMError

    if not artifact.supported:
        raise NativeError('unsupported rethrow prototype artifact')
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
        elif op == 'GET_INDEX':
            key = frame.stack.pop()
            target = frame.stack.pop()
            try:
                frame.stack.append(target[key])
            except Exception as exc:
                raise VMError(str(exc)) from exc
        elif op == 'CALL':
            count_args = instruction.arg
            if len(frame.stack) < count_args + 1:
                raise VMError('Stack underflow')
            args = [frame.stack.pop() for _ in range(count_args)][::-1]
            callee = frame.stack.pop()
            if callee is not _ERROR:
                raise NativeError('host calls are outside the prototype')
            try:
                frame.stack.append(build_error(*args))
            except Exception as exc:
                raise NativeError(f'error construction failed: {exc}') from exc
        elif op == 'PUSH_HANDLER':
            arg = instruction.arg
            state['handlers'].append(_Handler(
                arg['catch'], arg['end'], arg['name'], arg['catch_type'],
                len(frame.stack)))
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
            state['records'].append(record)
            state['thrown'] += 1
            if not state['handlers']:
                raise NativeError('uncaught throw outside the prototype')
            handler = state['handlers'].pop()
            if not matches_error(record, handler.catch_type):
                raise NativeError('typed catch mismatch outside the prototype')
            del frame.stack[handler.stack_size:]
            frame.env[handler.name] = record
            state['caught'] += 1
            frame.ip = handler.catch
            continue
        elif op == 'HALT':
            frame.halted = True
        else:
            raise NativeError(f'unsupported rethrow prototype op: {op}')
        frame.ip += 1


def _run(module: BytecodeModule, output=None,
         max_instructions: int = MAX_NATIVE_INSTRUCTIONS) -> dict[str, Any]:
    """Run only the private native-lowering module; never called by the public runtime."""

    artifact = _lower(module)
    state = {'handlers': [], 'records': [], 'thrown': 0, 'caught': 0}
    if not artifact.supported:
        return {'supported': False, 'output': [], 'result': None,
                'error': 'unsupported-rethrow-prototype',
                'artifact': artifact.to_dict(), 'handlers_open': 0,
                'thrown': 0, 'caught': 0}
    emitted = [] if output is None else output
    frame = _NativeFrame({'error': _ERROR})
    try:
        _execute(artifact, frame, state, max_instructions, emitted.append)
        result = frame.stack[-1] if frame.stack else None
    except Exception as exc:
        return {'supported': True, 'output': emitted, 'result': None,
                'error': f'{type(exc).__name__}: {exc}',
                'artifact': artifact.to_dict(),
                'handlers_open': len(state['handlers']),
                'thrown': state['thrown'], 'caught': state['caught']}
    return {'supported': True, 'output': emitted, 'result': result,
            'artifact': artifact.to_dict(),
            'handlers_open': len(state['handlers']),
            'thrown': state['thrown'], 'caught': state['caught']}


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
    output_match = baseline['output'] == candidate['output']
    result_match = baseline['result'] == candidate['result']
    cleanup_ok = candidate['handlers_open'] == 0
    baseline_err = baseline.get('error')
    candidate_err = candidate.get('error')
    err_match = (baseline_err is None) == (candidate_err is None)
    ok = err_match and output_match and result_match and cleanup_ok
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
    """Return a deterministic, explicitly private R3b-13 report."""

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
        'policy': ('private rethrow/caught-error prototype; no native binary; '
                   'not wired into the public native path'),
    }
