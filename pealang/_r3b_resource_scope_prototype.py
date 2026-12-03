"""Private R3b-7 normal-exit resource-scope prototype.

This module is private: it is not in the public API snapshot, analysis
namespaces, or the public native backend. It prototypes module-level, straight-
line ``using`` blocks that compile to ``SCOPE_ENTER`` and ``SCOPE_EXIT``. It
reuses the real ``ResourceScopeManager`` and ``dispose`` helpers, and requires
identical VM/prototype output, result, scope history, and cleanup log.

It does not model branches out of scopes, exception unwinding, ``finally``,
calls, collections, iterators, imports, async, or the ``scopes`` host namespace.
It produces no native binary and does not complete R3b. No evidence, approval,
or GA claim is created here.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Callable

from .bytecode import BytecodeModule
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
    native_supported,
)
from .resource_scopes import ResourceScopeManager

_FORMAT = 'pea-native-resource-scope-prototype-v1'
_SCOPE_OPS = ('SCOPE_ENTER', 'SCOPE_EXIT')
_ALLOWED_OPS = (frozenset(NATIVE_OPS) - {'JUMP', 'JUMP_IF_FALSE', 'STORE'}
                | frozenset(_SCOPE_OPS))
_RESERVED_NAMES = frozenset({
    'len', 'str', 'int', 'number', 'upper', 'lower', 'append', 'iter',
    'next', 'has_next', 'peek', 'error', 'scopes',
})
_RESOURCE_GLOBALS = frozenset({'outer', 'inner'})
_MAX_SCOPE_DEPTH = 32


class _Disposable:
    """A deterministic host resource used only by private parity checks."""

    def __init__(self, name: str, log: list[str]):
        self.name = name
        self.log = log

    def close(self) -> None:
        self.log.append('close ' + self.name)


def _make_globals(log: list[str]) -> dict[str, Any]:
    """Return fresh resource globals that append cleanup events to *log*."""

    return {
        'outer': _Disposable('outer', log),
        'inner': _Disposable('inner', log),
    }


@dataclass(frozen=True)
class _ResourceScopeArtifact:
    """A private IR artifact for normal-exit resource-scope programs."""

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


def _valid_name(arg: Any) -> bool:
    return (isinstance(arg, str) and bool(arg)
            and arg not in _RESERVED_NAMES)


def _supported(module: BytecodeModule) -> bool:
    """Return whether *module* fits the private normal-exit scope prototype."""

    if module.functions:
        return False
    instructions = module.code.instructions
    if not any(item.op == 'SCOPE_ENTER' for item in instructions):
        return False
    if not all(_encode_constant(value) is not None
               for value in module.constants):
        return False

    depth = 0
    active: list[str] = []
    bound = set(_RESOURCE_GLOBALS)
    for index, instruction in enumerate(instructions):
        op = instruction.op
        if op not in _ALLOWED_OPS:
            return False
        if op == 'CONST' and not _valid_constant_index(
                module.constants, instruction.arg):
            return False
        if op in ('CONST', 'NULL', 'TRUE', 'FALSE'):
            depth += 1
            continue
        if op == 'LOAD':
            name = instruction.arg
            if not isinstance(name, str) or name not in bound:
                return False
            if name in _RESOURCE_GLOBALS:
                following = instructions[index + 1] if index + 1 < len(
                    instructions) else None
                if following is None or following.op != 'SCOPE_ENTER':
                    return False
            depth += 1
            continue
        if op == 'SCOPE_ENTER':
            arg = instruction.arg
            if not isinstance(arg, dict) or set(arg) != {'name'} \
                    or not _valid_name(arg['name']):
                return False
            name = arg['name']
            if depth != 1 or len(active) >= _MAX_SCOPE_DEPTH:
                return False
            if name in active:
                return False
            active.append(name)
            bound.add(name)
            depth = 0
            continue
        if op == 'SCOPE_EXIT':
            if instruction.arg is not None or depth != 0 or not active:
                return False
            active.pop()
            continue
        if op == 'PRINT' or op == 'POP':
            if depth < 1:
                return False
            depth -= 1
            continue
        if op in BINARY_OPS:
            if depth < 2:
                return False
            depth -= 1
            continue
        if op in ('NEG', 'NOT'):
            if depth < 1:
                return False
            continue
        if op == 'HALT':
            if depth != 0 or active:
                return False
            continue
        return False
    return depth == 0 and not active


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


def _lower(module: BytecodeModule) -> _ResourceScopeArtifact:
    """Lower *module* to the private scope IR, or fail closed."""

    if not _supported(module):
        return _ResourceScopeArtifact(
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
        elif op == 'LOAD':
            arg = str(instruction.arg)
        elif op == 'SCOPE_ENTER':
            arg = {'name': str(instruction.arg['name'])}
        elif op == 'SCOPE_EXIT':
            arg = None
        else:
            arg = None
        instructions.append(NativeInstruction(op, arg, instruction.line))
    ir = tuple(instructions)
    return _ResourceScopeArtifact(
        source_name=module.source_name, format=_FORMAT, instructions=ir,
        constants=constants,
        digest=_digest(module.source_name, ir, constants), supported=True,
    )


def _scope_state(manager: ResourceScopeManager) -> dict[str, Any]:
    return {
        'active': [scope.name for scope in manager.scopes],
        'history': list(manager.history),
    }


def _execute(artifact: _ResourceScopeArtifact, frame: _NativeFrame,
             manager: ResourceScopeManager, max_instructions: int,
             emit: Callable[[Any], Any]) -> None:
    """Execute private scope IR against real scope helpers and Python values."""

    if not artifact.supported:
        raise NativeError('unsupported resource-scope prototype artifact')
    scopes = []
    count = len(artifact.instructions)
    while not frame.halted and frame.ip < count:
        if frame.steps >= max_instructions:
            from .vm import VMError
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
                from .vm import VMError
                raise VMError(
                    f"Undefined variable '{instruction.arg}' at line {instruction.line}")
            frame.stack.append(frame.env[instruction.arg])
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
        elif op == 'SCOPE_ENTER':
            value = frame.stack.pop()
            name = instruction.arg['name']
            scope = manager.enter(name, value)
            scopes.append(scope)
            frame.env[name] = value
        elif op == 'SCOPE_EXIT':
            if scopes:
                manager.exit(scopes.pop())
        elif op == 'HALT':
            frame.halted = True
        else:
            raise NativeError(f'unsupported resource-scope prototype op: {op}')
        frame.ip += 1


def _run(module: BytecodeModule, output=None, globals=None, dispose_log=None,
         max_instructions: int = MAX_NATIVE_INSTRUCTIONS) -> dict[str, Any]:
    """Run only the private native-lowering module; never called by the public runtime."""

    artifact = _lower(module)
    if not artifact.supported:
        return {'supported': False, 'output': [], 'result': None,
                'error': 'unsupported-resource-scope-prototype',
                'artifact': artifact.to_dict(), 'scope': {'active': [], 'history': []},
                'dispose_log': []}
    emitted = [] if output is None else output
    log = [] if dispose_log is None else dispose_log
    manager = ResourceScopeManager()
    frame = _NativeFrame(dict(globals or {}))
    try:
        _execute(artifact, frame, manager, max_instructions, emitted.append)
        result = frame.stack[-1] if frame.stack else None
    except Exception as exc:
        return {'supported': True, 'output': emitted, 'result': None,
                'error': f'{type(exc).__name__}: {exc}',
                'artifact': artifact.to_dict(),
                'scope': _scope_state(manager), 'dispose_log': list(log)}
    return {'supported': True, 'output': emitted, 'result': result,
            'artifact': artifact.to_dict(), 'scope': _scope_state(manager),
            'dispose_log': list(log)}


def _vm_run(module: BytecodeModule, globals=None, output=None,
            max_instructions: int = MAX_NATIVE_INSTRUCTIONS) -> dict[str, Any]:
    """Run the real VM with the supplied resource globals."""

    from .vm import VirtualMachine

    manager = ResourceScopeManager()
    emitted = [] if output is None else output
    vm = VirtualMachine(emitted.append, max_instructions=max_instructions,
                        scope_manager=manager)
    result = vm.run(module, globals)
    return {'output': emitted, 'result': result,
            'scope': _scope_state(manager), 'instructions': vm.instructions}


def _verify(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    """Require identical VM/prototype output, result, and scope cleanup."""

    artifact = _lower(module)
    candidate_log: list[str] = []
    candidate = _run(
        module, globals=_make_globals(candidate_log), dispose_log=candidate_log,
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
            'scope_match': False,
            'dispose_match': False,
            'cleanup_ok': False,
        }

    baseline_log: list[str] = []
    baseline = _vm_run(
        module, globals=_make_globals(baseline_log),
        max_instructions=kwargs.get('max_instructions', MAX_NATIVE_INSTRUCTIONS))
    baseline['dispose_log'] = list(baseline_log)
    output_match = baseline['output'] == candidate['output']
    result_match = baseline['result'] == candidate['result']
    scope_match = baseline['scope'] == candidate['scope']
    dispose_match = baseline['dispose_log'] == candidate['dispose_log']
    cleanup_ok = (not candidate['scope']['active']
                  and scope_match and dispose_match)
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
        'scope_match': scope_match,
        'dispose_match': dispose_match,
        'cleanup_ok': cleanup_ok,
    }


def _report(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    """Return a deterministic, explicitly private R3b-7 report."""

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
        'policy': ('private normal-exit resource-scope prototype; no native '
                   'binary; not wired into the public native path'),
    }
