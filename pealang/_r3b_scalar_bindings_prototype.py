"""Private R3b-8 scalar-stdlib binding prototype.

This module is private: it is not in the public API snapshot, analysis
namespaces, or the public native backend. It prototypes the VM's six scalar
host builtins -- ``len``, ``str``, ``int``, ``number``, ``upper``, and ``lower``
-- using the same ``LOAD``/``CALL`` bytecode shape and the same callable
dispatch. It admits only one-argument scalar calls with statically known scalar
operands and verifies exact output/result parity against the standard VM.

It does not model collection, iterator, error, scope, import, async, branch,
binary-op, or user-function behavior. It produces no native binary and does not
complete R3b. No evidence, approval, or GA claim is created here.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any, Callable

from .bytecode import BytecodeModule
from .native_backend import (
    MAX_NATIVE_INSTRUCTIONS,
    NATIVE_FORMAT,
    NativeError,
    NativeInstruction,
    _NativeFrame,
    _decode_constant,
    _encode_constant,
    _standard_run,
    native_supported,
)

_FORMAT = 'pea-native-scalar-bindings-prototype-v1'
_ALLOWED_OPS = frozenset({
    'CONST', 'NULL', 'TRUE', 'FALSE', 'LOAD', 'STORE', 'POP', 'PRINT',
    'CALL', 'HALT',
})
_ARG_TYPES = {
    'len': frozenset({'str'}),
    'str': frozenset({'none', 'bool', 'int', 'float', 'str'}),
    'int': frozenset({'bool', 'int', 'float'}),
    'number': frozenset({'bool', 'int', 'float'}),
    'upper': frozenset({'str'}),
    'lower': frozenset({'str'}),
}
_RESULT_TYPES = {
    'len': 'int',
    'str': 'str',
    'int': 'int',
    'number': 'float',
    'upper': 'str',
    'lower': 'str',
}


def _b_len(value):
    return len(value)


def _b_str(value):
    return str(value)


def _b_int(value):
    return int(value)


def _b_number(value):
    return float(value)


def _b_upper(value):
    return str(value).upper()


def _b_lower(value):
    return str(value).lower()


_BUILTINS: dict[str, Callable[[Any], Any]] = {
    'len': _b_len,
    'str': _b_str,
    'int': _b_int,
    'number': _b_number,
    'upper': _b_upper,
    'lower': _b_lower,
}


@dataclass(frozen=True)
class _ScalarBindingsArtifact:
    """A private IR artifact for scalar builtin-call programs."""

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


def _scalar_type(value: Any) -> str | None:
    if value is None:
        return 'none'
    if type(value) is bool:
        return 'bool'
    if type(value) is int:
        return 'int'
    if type(value) is float and math.isfinite(value):
        return 'float'
    if type(value) is str and value.isascii():
        return 'str'
    return None


def _check_arg(name: str, value: Any) -> None:
    kind = _scalar_type(value)
    if kind not in _ARG_TYPES[name]:
        raise NativeError(
            f'{name}() argument type {kind or "unsupported"} is outside the prototype')


def _call_shapes(module: BytecodeModule) -> dict[int, tuple[str, str]]:
    """Map every ``CALL`` to ``(builtin, result_type)``, or fail closed.

    A host builtin may only be loaded as the callee immediately preceding its
    one scalar operand and ``CALL 1``. Scalar results may be stored in ordinary
    locals, but no host callable may be stored, printed, popped, or left on the
    stack at ``HALT``.
    """

    instructions = module.code.instructions
    shapes: dict[int, tuple[str, str]] = {}
    stack_types: list[str] = []
    env_types: dict[str, str] = {}

    def constant_kind(instruction) -> str | None:
        if not isinstance(instruction.arg, int) or isinstance(
                instruction.arg, bool) \
                or not 0 <= instruction.arg < len(module.constants):
            return None
        return _scalar_type(module.constants[instruction.arg])

    def scalar_kind(instruction) -> str | None:
        op = instruction.op
        if op == 'CONST':
            return constant_kind(instruction)
        if op == 'NULL':
            return 'none'
        if op == 'TRUE' or op == 'FALSE':
            return 'bool'
        if op == 'LOAD':
            name = instruction.arg
            return None if name in _BUILTINS else env_types.get(name)
        return None

    for index, instruction in enumerate(instructions):
        op = instruction.op
        if op not in _ALLOWED_OPS:
            return {}
        if op == 'CONST':
            kind = constant_kind(instruction)
            if kind is None:
                return {}
            stack_types.append(kind)
        elif op == 'NULL':
            stack_types.append('none')
        elif op == 'TRUE' or op == 'FALSE':
            stack_types.append('bool')
        elif op == 'LOAD':
            name = instruction.arg
            if name in _BUILTINS:
                if index + 2 >= len(instructions):
                    return {}
                operand = instructions[index + 1]
                call = instructions[index + 2]
                if call.op != 'CALL' or call.arg != 1 \
                        or scalar_kind(operand) not in _ARG_TYPES[name]:
                    return {}
                stack_types.append('host')
            elif name in env_types:
                if env_types[name] == 'host':
                    return {}
                stack_types.append(env_types[name])
            else:
                return {}
        elif op == 'CALL':
            if instruction.arg != 1 or len(stack_types) < 2:
                return {}
            operand_type = stack_types.pop()
            callee_type = stack_types.pop()
            callee = instructions[index - 2] if index >= 2 else None
            if callee_type != 'host' or callee is None \
                    or callee.op != 'LOAD' or callee.arg not in _BUILTINS \
                    or operand_type not in _ARG_TYPES[callee.arg]:
                return {}
            result_type = _RESULT_TYPES[callee.arg]
            shapes[index] = (callee.arg, result_type)
            stack_types.append(result_type)
        elif op == 'STORE':
            name = instruction.arg
            if not isinstance(name, str) or not name or name in _BUILTINS \
                    or not stack_types:
                return {}
            stored = stack_types.pop()
            if stored == 'host':
                return {}
            env_types[name] = stored
        elif op in ('POP', 'PRINT'):
            if not stack_types or stack_types.pop() == 'host':
                return {}
        elif op == 'HALT':
            if index != len(instructions) - 1 or stack_types:
                return {}
        else:
            return {}
    if not shapes or stack_types:
        return {}
    return shapes


def _supported(module: BytecodeModule) -> bool:
    """Return whether *module* fits the private scalar-binding prototype."""

    if module.functions:
        return False
    if any(_scalar_type(value) is None for value in module.constants):
        return False
    shapes = _call_shapes(module)
    return bool(shapes) and all(
        instruction.op != 'CALL' or index in shapes
        for index, instruction in enumerate(module.code.instructions))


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


def _lower(module: BytecodeModule) -> _ScalarBindingsArtifact:
    """Lower *module* to the private scalar IR, or fail closed."""

    if not _supported(module):
        return _ScalarBindingsArtifact(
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
        elif op == 'CALL':
            arg = int(instruction.arg)
        elif op in ('LOAD', 'STORE'):
            arg = str(instruction.arg)
        else:
            arg = None
        instructions.append(NativeInstruction(op, arg, instruction.line))
    ir = tuple(instructions)
    return _ScalarBindingsArtifact(
        source_name=module.source_name, format=_FORMAT, instructions=ir,
        constants=constants,
        digest=_digest(module.source_name, ir, constants), supported=True,
    )


def _execute(artifact: _ScalarBindingsArtifact, frame: _NativeFrame,
             max_instructions: int, emit: Callable[[Any], Any]) -> None:
    """Execute private scalar IR with the six admitted host wrappers."""

    from .vm import VMError

    if not artifact.supported:
        raise NativeError('unsupported scalar-bindings prototype artifact')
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
        elif op == 'CALL':
            count_args = instruction.arg
            if len(frame.stack) < count_args + 1:
                raise VMError('Stack underflow')
            args = [frame.stack.pop() for _ in range(count_args)][::-1]
            callee = frame.stack.pop()
            if callee not in _BUILTINS.values():
                raise NativeError('host callable is outside the prototype')
            name = next(key for key, value in _BUILTINS.items()
                        if value is callee)
            _check_arg(name, args[0])
            frame.stack.append(callee(*args))
        elif op == 'HALT':
            frame.halted = True
        else:
            raise NativeError(f'unsupported scalar-bindings prototype op: {op}')
        frame.ip += 1


def _run(module: BytecodeModule, output=None,
         max_instructions: int = MAX_NATIVE_INSTRUCTIONS) -> dict[str, Any]:
    """Run only the private native-lowering module; never called by the public runtime."""

    artifact = _lower(module)
    if not artifact.supported:
        return {'supported': False, 'output': [], 'result': None,
                'error': 'unsupported-scalar-bindings-prototype',
                'artifact': artifact.to_dict()}
    emitted = [] if output is None else output
    frame = _NativeFrame(dict(_BUILTINS))
    try:
        _execute(artifact, frame, max_instructions, emitted.append)
        result = frame.stack[-1] if frame.stack else None
    except Exception as exc:
        return {'supported': True, 'output': emitted, 'result': None,
                'error': f'{type(exc).__name__}: {exc}',
                'artifact': artifact.to_dict()}
    return {'supported': True, 'output': emitted, 'result': result,
            'artifact': artifact.to_dict()}


def _verify(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    """Require identical VM/prototype output and result."""

    artifact = _lower(module)
    candidate = _run(
        module,
        max_instructions=kwargs.get('max_instructions', MAX_NATIVE_INSTRUCTIONS))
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
        }
    baseline = _standard_run(module)
    output_match = baseline['output'] == candidate['output']
    result_match = baseline['result'] == candidate['result']
    ok = 'error' not in candidate and output_match and result_match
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
    }


def _report(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    """Return a deterministic, explicitly private R3b-8 report."""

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
        'policy': ('private scalar-binding prototype; no native binary; not '
                   'wired into the public native path'),
    }
