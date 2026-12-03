"""Private R3b-3 function-call lowering prototype.

This module is private: it is not in the public API snapshot, analysis
namespaces, or the public native backend. It prototypes ``FUNCTION``, ``CALL``,
and ``RETURN`` semantics against the standard VM, including recursion, literal
defaults, and closure capture. It does not produce a native binary and does not
complete R3b. No evidence, approval, or GA claim is created here.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any, Callable

from .bytecode import BytecodeModule
from .native_backend import (
    BINARY_OPS,
    MAX_NATIVE_INSTRUCTIONS,
    NATIVE_FORMAT,
    NATIVE_OPS,
    NativeError,
    NativeInstruction,
    _binary,
    _decode_constant,
    _encode_constant,
    _standard_run,
    native_supported,
)

_FORMAT = 'pea-native-call-prototype-v1'
_CALL_OPS = ('FUNCTION', 'CALL', 'RETURN')
_ALLOWED_OPS = frozenset(NATIVE_OPS) | frozenset(_CALL_OPS)
_MAX_FRAMES = 64
_MAX_ARGS = 64


@dataclass(frozen=True)
class _FunctionCode:
    """A lowered function body with literal-only defaults."""

    name: str
    params: tuple[str, ...]
    defaults: tuple[tuple[str, Any], ...]
    instructions: tuple[NativeInstruction, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            'name': self.name,
            'params': list(self.params),
            'defaults': [list(item) for item in self.defaults],
            'instructions': [item.to_dict() for item in self.instructions],
        }


@dataclass(frozen=True)
class _CallArtifact:
    """A private IR artifact for function-call programs."""

    source_name: str
    format: str
    instructions: tuple[NativeInstruction, ...]
    functions: tuple[_FunctionCode, ...]
    constants: tuple[dict[str, Any], ...]
    digest: str
    supported: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            'source_name': self.source_name,
            'format': self.format,
            'instructions': [item.to_dict() for item in self.instructions],
            'functions': [function.to_dict() for function in self.functions],
            'constants': list(self.constants),
            'digest': self.digest,
            'supported': self.supported,
        }

    def dumps(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, default=str)


@dataclass
class _PrototypeFunction:
    """A callable created by the private ``FUNCTION`` handler."""

    code: _FunctionCode
    closure: dict[str, Any]


class _Frame:
    """One call frame sharing the prototype's value stack."""

    __slots__ = ('name', 'instructions', 'env', 'ip', 'stack_base')

    def __init__(self, name: str, instructions: tuple[NativeInstruction, ...],
                 env: dict[str, Any], stack_base: int):
        self.name = name
        self.instructions = instructions
        self.env = env
        self.ip = 0
        self.stack_base = stack_base


def _valid_constant_index(constants: list[Any], arg: Any) -> bool:
    return (isinstance(arg, int) and not isinstance(arg, bool)
            and 0 <= arg < len(constants))


def _supported(module: BytecodeModule) -> bool:
    """Return whether *module* fits the private call prototype."""

    if not module.functions:
        return False
    if not any(instruction.op == 'CALL'
               for instruction in module.code.instructions):
        return False
    for code in (module.code, *module.functions.values()):
        for instruction in code.instructions:
            if instruction.op not in _ALLOWED_OPS:
                return False
            if instruction.op == 'CONST' and not _valid_constant_index(
                    module.constants, instruction.arg):
                return False
            if instruction.op == 'FUNCTION':
                if (not isinstance(instruction.arg, str)
                        or instruction.arg not in module.functions):
                    return False
            if instruction.op == 'CALL':
                if (not isinstance(instruction.arg, int)
                        or isinstance(instruction.arg, bool)
                        or not 0 <= instruction.arg <= _MAX_ARGS):
                    return False
    if not all(_encode_constant(value) is not None
               for value in module.constants):
        return False
    for code in module.functions.values():
        if not all(_encode_constant(value) is not None
                   for value in code.defaults.values()):
            return False
    return True


def _digest(source_name: str, instructions: tuple[NativeInstruction, ...],
            functions: tuple[_FunctionCode, ...],
            constants: tuple[dict[str, Any], ...]) -> str:
    payload = {
        'format': _FORMAT,
        'source_name': source_name,
        'instructions': [item.to_dict() for item in instructions],
        'functions': [function.to_dict() for function in functions],
        'constants': list(constants),
    }
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(',', ':'), default=str,
    ).encode('utf-8')).hexdigest()


def _lower_instructions(instructions, constants) -> tuple[NativeInstruction, ...]:
    lowered: list[NativeInstruction] = []
    for instruction in instructions:
        op = instruction.op
        if op == 'CONST':
            arg: Any = _encode_constant(constants[instruction.arg])
        elif op in ('LOAD', 'STORE', 'FUNCTION'):
            arg = str(instruction.arg)
        elif op in ('JUMP', 'JUMP_IF_FALSE', 'CALL'):
            arg = int(instruction.arg)
        else:
            arg = None
        lowered.append(NativeInstruction(op, arg, instruction.line))
    return tuple(lowered)


def _lower(module: BytecodeModule) -> _CallArtifact:
    """Lower *module* to the private call IR, or fail closed."""

    if not _supported(module):
        return _CallArtifact(
            source_name=module.source_name, format=_FORMAT,
            instructions=(), functions=(), constants=(),
            digest=_digest(module.source_name, (), (), ()), supported=False,
        )
    constants = tuple(_encode_constant(value) for value in module.constants)
    functions = tuple(
        _FunctionCode(
            name=name,
            params=tuple(module.functions[name].params),
            defaults=tuple(
                (param, module.functions[name].defaults[param])
                for param in module.functions[name].params
                if param in module.functions[name].defaults
            ),
            instructions=_lower_instructions(
                module.functions[name].instructions, module.constants),
        )
        for name in sorted(module.functions)
    )
    instructions = _lower_instructions(
        module.code.instructions, module.constants)
    return _CallArtifact(
        source_name=module.source_name, format=_FORMAT,
        instructions=instructions, functions=functions, constants=constants,
        digest=_digest(module.source_name, instructions, functions, constants),
        supported=True,
    )


def _pop_frame(frames: list[_Frame], stack: list[Any]) -> _Frame:
    frame = frames.pop()
    del stack[frame.stack_base:]
    return frame


def _execute(artifact: _CallArtifact, emit: Callable[[Any], Any],
             max_instructions: int) -> Any:
    """Execute the private call IR against Python values for parity checks."""

    from .vm import VMError

    if not artifact.supported:
        raise NativeError('unsupported call prototype artifact')
    functions = {function.name: function for function in artifact.functions}
    frames = [_Frame('<module>', artifact.instructions, {}, 0)]
    stack: list[Any] = []
    steps = 0
    result: Any = None

    while frames:
        frame = frames[-1]
        if frame.ip >= len(frame.instructions):
            _pop_frame(frames, stack)
            continue
        if steps >= max_instructions:
            raise VMError('VM instruction limit exceeded')
        steps += 1
        instruction = frame.instructions[frame.ip]
        frame.ip += 1
        op = instruction.op

        if op == 'CONST':
            stack.append(_decode_constant(instruction.arg))
        elif op == 'NULL':
            stack.append(None)
        elif op == 'TRUE':
            stack.append(True)
        elif op == 'FALSE':
            stack.append(False)
        elif op == 'LOAD':
            if instruction.arg not in frame.env:
                raise VMError(
                    f"Undefined variable '{instruction.arg}' at line {instruction.line}")
            stack.append(frame.env[instruction.arg])
        elif op == 'STORE':
            frame.env[instruction.arg] = stack.pop()
        elif op == 'POP':
            stack.pop()
        elif op == 'PRINT':
            emit(stack.pop())
        elif op in BINARY_OPS:
            right = stack.pop()
            left = stack.pop()
            stack.append(_binary(op, left, right))
        elif op == 'NEG':
            stack.append(-stack.pop())
        elif op == 'NOT':
            stack.append(not bool(stack.pop()))
        elif op == 'JUMP':
            frame.ip = instruction.arg
        elif op == 'JUMP_IF_FALSE':
            if not bool(stack.pop()):
                frame.ip = instruction.arg
        elif op == 'FUNCTION':
            if instruction.arg not in functions:
                raise NativeError(f'unknown function {instruction.arg!r}')
            stack.append(_PrototypeFunction(functions[instruction.arg],
                                            frame.env))
        elif op == 'CALL':
            count = instruction.arg
            if len(stack) < count + 1:
                raise VMError('Stack underflow')
            args = [stack.pop() for _ in range(count)][::-1]
            callee = stack.pop()
            if not isinstance(callee, _PrototypeFunction):
                raise NativeError('host calls are outside the call prototype')
            code = callee.code
            required = len(code.params) - len(code.defaults)
            if not required <= len(args) <= len(code.params):
                raise VMError(
                    f'Expected {required} to {len(code.params)} arguments, '
                    f'got {len(args)}')
            if len(frames) >= _MAX_FRAMES:
                raise VMError('call prototype frame limit exceeded')
            env = dict(callee.closure)
            env.update(code.defaults)
            env.update(zip(code.params, args))
            frames.append(_Frame(code.name, code.instructions, env, len(stack)))
        elif op == 'RETURN':
            value = stack.pop()
            _pop_frame(frames, stack)
            if frames:
                stack.append(value)
            result = value
        elif op == 'HALT':
            result = stack[-1] if stack else None
            break
        else:
            raise NativeError(f'unsupported call prototype op: {op}')

    return result


def _run(module: BytecodeModule, output=None,
         max_instructions: int = MAX_NATIVE_INSTRUCTIONS) -> dict[str, Any]:
    """Run only the private native-lowering module; never called by the public runtime."""

    artifact = _lower(module)
    if not artifact.supported:
        return {'supported': False, 'output': [], 'result': None,
                'error': 'unsupported-call-prototype',
                'artifact': artifact.to_dict()}
    emitted = [] if output is None else output
    try:
        result = _execute(artifact, emitted.append, max_instructions)
    except Exception as exc:
        return {'supported': True, 'output': emitted, 'result': None,
                'error': f'{type(exc).__name__}: {exc}',
                'artifact': artifact.to_dict()}
    return {'supported': True, 'output': emitted, 'result': result,
            'artifact': artifact.to_dict()}


def _verify(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    """Require identical VM and private-prototype output and result."""

    baseline = _standard_run(module)
    candidate = _run(module, max_instructions=kwargs.get(
        'max_instructions', MAX_NATIVE_INSTRUCTIONS))
    artifact = candidate['artifact']
    output_match = baseline['output'] == candidate['output']
    result_match = baseline['result'] == candidate['result']
    ok = ('error' not in candidate and output_match and result_match)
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
    }


def _report(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    """Return a deterministic, explicitly private R3b-3 report."""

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
