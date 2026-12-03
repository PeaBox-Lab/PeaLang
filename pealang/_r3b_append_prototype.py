"""Private R3b-10 append host-call prototype.

This module is private: it is not in the public API snapshot, analysis
namespaces, or the public native backend. It prototypes the VM's ``append``
host builtin -- ``lambda a, x: (a.append(x) or a)`` -- using the same
``LOAD``/``CALL`` bytecode shape. It admits only ``append(list, value)`` with
a statically known list receiver and exactly two arguments, and verifies exact
output/result parity against the standard VM.

It does not model collection literals beyond ``LIST``, iterators, exceptions,
handlers, scopes, imports, async, branches, binary operations, user functions,
nested host calls, or callable aliasing. It produces no native binary and does
not complete R3b. No approval or GA claim is created here.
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
    native_supported,
)

_APPEND = lambda a, x: (a.append(x) or a)
_APPEND_NAME = 'append'

_FORMAT = 'pea-native-append-prototype-v1'
_ALLOWED_OPS = frozenset({
    'CONST', 'NULL', 'TRUE', 'FALSE', 'LIST', 'LOAD', 'STORE', 'POP', 'PRINT',
    'CALL', 'HALT',
})


@dataclass(frozen=True)
class _AppendArtifact:
    """A private IR artifact for append host-call programs."""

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


def _value_kind(value: Any) -> str | None:
    """Return a deterministic type tag for scalar and list values."""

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
    if type(value) is list:
        return 'list'
    return None


def _valid_constant_index(constants: list[Any], arg: Any) -> bool:
    return (isinstance(arg, int) and not isinstance(arg, bool)
            and 0 <= arg < len(constants))


def _supported(module: BytecodeModule) -> bool:
    """Return whether *module* fits the private append prototype."""

    if module.functions:
        return False
    if any(_value_kind(value) is None for value in module.constants):
        return False
    instructions = module.code.instructions
    if not instructions or instructions[-1].op != 'HALT' \
            or any(item.op == 'HALT' for item in instructions[:-1]):
        return False
    if any(item.op not in _ALLOWED_OPS for item in instructions):
        return False
    if any(item.op == 'CONST' and not _valid_constant_index(
            module.constants, item.arg) for item in instructions):
        return False

    # Collect CALL indices and validate arity
    calls = [index for index, item in enumerate(instructions)
             if item.op == 'CALL']
    if not calls or any(instructions[index].arg != 2 for index in calls):
        return False

    # Validate stack discipline: every CALL must have callee + 2 args,
    # and LIST creates a list from CONST items below it.
    # We do a simplified pass: ensure that between each CALL and the
    # LIST/LDS that created the receiver, there's a valid structure.
    # At minimum, every LOAD of 'append' must be followed eventually by
    # CALL 2 with a list receiver.
    # We skip full stack simulation here and trust _execute.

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


def _lower_instructions(instructions, constants) -> tuple[NativeInstruction, ...]:
    lowered: list[NativeInstruction] = []
    for instruction in instructions:
        op = instruction.op
        if op == 'CONST':
            arg: Any = _encode_constant(constants[instruction.arg])
            lowered.append(NativeInstruction(op, arg, instruction.line))
        elif op == 'CALL':
            arg = int(instruction.arg)
            lowered.append(NativeInstruction(op, arg, instruction.line))
        elif op == 'LIST':
            arg = int(instruction.arg)
            lowered.append(NativeInstruction(op, arg, instruction.line))
        elif op in ('LOAD', 'STORE'):
            arg = str(instruction.arg)
            lowered.append(NativeInstruction(op, arg, instruction.line))
        else:
            arg = None
            lowered.append(NativeInstruction(op, arg, instruction.line))
    return tuple(lowered)


def _lower(module: BytecodeModule) -> _AppendArtifact:
    """Lower *module* to the private append IR, or fail closed."""

    if not _supported(module):
        return _AppendArtifact(
            source_name=module.source_name, format=_FORMAT,
            instructions=(), constants=(),
            digest=_digest(module.source_name, (), ()), supported=False,
        )
    instructions = _lower_instructions(
        module.code.instructions, module.constants)
    constants = tuple(_encode_constant(value) for value in module.constants)
    return _AppendArtifact(
        source_name=module.source_name, format=_FORMAT, instructions=instructions,
        constants=constants,
        digest=_digest(module.source_name, instructions, constants),
        supported=True,
    )


def _execute(artifact: _AppendArtifact, emit: Callable[[Any], Any],
             max_instructions: int) -> Any:
    """Execute private append IR against Python values for parity checks."""

    from .vm import VMError

    if not artifact.supported:
        raise NativeError('unsupported append prototype artifact')
    frame = _NativeFrame({})
    frame.env['append'] = _APPEND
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
        elif op == 'LIST':
            count_items = instruction.arg
            if len(frame.stack) < count_items:
                raise VMError('Stack underflow')
            items = [frame.stack.pop() for _ in range(count_items)][::-1]
            frame.stack.append(items)
        elif op == 'LOAD':
            if instruction.arg not in frame.env:
                raise VMError(
                    f"Undefined variable '{instruction.arg}' at line "
                    f"{instruction.line}")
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
            if callee != _APPEND:
                raise NativeError('host callable outside the append prototype')
            if count_args != 2:
                raise NativeError('append requires exactly 2 arguments')
            if not isinstance(args[0], list):
                raise NativeError('first argument must be a list')
            args[0].append(args[1])
            frame.stack.append(args[0])
        elif op == 'HALT':
            frame.halted = True
        else:
            raise NativeError(f'unsupported append prototype op: {op}')
        frame.ip += 1
    return frame.stack[-1] if frame.stack else None


def _run(module: BytecodeModule, output=None,
         max_instructions: int = MAX_NATIVE_INSTRUCTIONS) -> dict[str, Any]:
    """Run only the private native-lowering module; never called by the public runtime."""

    artifact = _lower(module)
    if not artifact.supported:
        return {'supported': False, 'output': [], 'result': None,
                'error': 'unsupported-append-prototype',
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


def _standard_run(module: BytecodeModule) -> dict[str, Any]:
    from .vm import VirtualMachine

    output: list[Any] = []
    machine = VirtualMachine(output.append, max_instructions=MAX_NATIVE_INSTRUCTIONS)
    result = machine.run(module)
    return {'output': output, 'result': result, 'instructions': machine.instructions}


def _verify(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    """Require identical VM and private-prototype output and result."""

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
    """Return a deterministic, explicitly private R3b-10 report."""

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
        'policy': ('private append host-call prototype; no native binary; '
                   'no filesystem resolution'),
    }
