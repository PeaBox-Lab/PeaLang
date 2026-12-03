"""Private R3b-9 import/module lowering prototype.

This module is private: it is not in the public API snapshot, analysis
namespaces, or the public native backend. It lowers module-level ``IMPORT``,
``EXPORT``, and exported scalar ``GET_PROPERTY`` reads into
``pea-native-import-prototype-v1``. Modules are supplied through an in-memory
loader, so the prototype performs no filesystem I/O and no nested imports.

It checks real VM parity using the same injected loader. It does not model
functions, calls, collections, iterators, exceptions, scopes, async, branches,
binary operations, import manifests, or physical module resolution. It produces
no native binary and does not complete R3b. No approval or GA claim is created
here.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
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

_FORMAT = 'pea-native-import-prototype-v1'
_MAIN_OPS = frozenset({
    'CONST', 'NULL', 'TRUE', 'FALSE', 'LOAD', 'STORE', 'GET_PROPERTY', 'PRINT',
    'IMPORT', 'HALT',
})
_CHILD_OPS = frozenset({'CONST', 'NULL', 'TRUE', 'FALSE', 'LOAD', 'STORE',
                        'EXPORT', 'PRINT', 'POP', 'HALT'})


@dataclass(frozen=True)
class _ModuleArtifact:
    """A lowered in-memory child module."""

    path: str
    source_name: str
    instructions: tuple[NativeInstruction, ...]
    constants: tuple[dict[str, Any], ...]
    exports: tuple[str, ...]
    digest: str

    def to_dict(self) -> dict[str, Any]:
        return {
            'path': self.path,
            'source_name': self.source_name,
            'instructions': [item.to_dict() for item in self.instructions],
            'constants': list(self.constants),
            'exports': list(self.exports),
            'digest': self.digest,
        }


@dataclass(frozen=True)
class _ImportArtifact:
    """A lowered main module and its admitted child modules."""

    source_name: str
    format: str
    instructions: tuple[NativeInstruction, ...]
    constants: tuple[dict[str, Any], ...]
    modules: tuple[_ModuleArtifact, ...]
    digest: str
    supported: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            'source_name': self.source_name,
            'format': self.format,
            'instructions': [item.to_dict() for item in self.instructions],
            'constants': list(self.constants),
            'modules': [module.to_dict() for module in self.modules],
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


def _valid_index(constants: list[Any], arg: Any) -> bool:
    return (isinstance(arg, int) and not isinstance(arg, bool)
            and 0 <= arg < len(constants))


def _digest(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(',', ':'), default=str,
    ).encode('utf-8')).hexdigest()


def _lower_instructions(instructions, constants) -> tuple[NativeInstruction, ...]:
    lowered: list[NativeInstruction] = []
    for instruction in instructions:
        op = instruction.op
        if op == 'CONST':
            arg: Any = _encode_constant(constants[instruction.arg])
        elif op in ('LOAD', 'STORE', 'EXPORT', 'GET_PROPERTY'):
            arg = str(instruction.arg)
        elif op == 'IMPORT':
            arg = dict(instruction.arg)
        else:
            arg = None
        lowered.append(NativeInstruction(op, arg, instruction.line))
    return tuple(lowered)


def _module_artifact(path: str, module: BytecodeModule) -> _ModuleArtifact | None:
    if module.functions:
        return None
    if any(_scalar_type(value) is None for value in module.constants):
        return None
    instructions = module.code.instructions
    if not instructions or instructions[-1].op != 'HALT' \
            or any(item.op == 'HALT' for item in instructions[:-1]):
        return None
    if any(item.op not in _CHILD_OPS for item in instructions):
        return None
    if any(item.op == 'CONST' and not _valid_index(module.constants, item.arg)
           for item in instructions):
        return None
    exports: list[str] = []
    stack = 0
    env: set[str] = set()
    for index, instruction in enumerate(instructions):
        op = instruction.op
        if op in ('CONST', 'NULL', 'TRUE', 'FALSE'):
            stack += 1
        elif op == 'LOAD':
            if not isinstance(instruction.arg, str) \
                    or instruction.arg not in env:
                return None
            stack += 1
        elif op == 'STORE':
            if not isinstance(instruction.arg, str) or not instruction.arg \
                    or stack < 1:
                return None
            env.add(instruction.arg)
            stack -= 1
        elif op == 'EXPORT':
            if not isinstance(instruction.arg, str) \
                    or instruction.arg not in env:
                return None
            if instruction.arg not in exports:
                exports.append(instruction.arg)
        elif op in ('POP', 'PRINT'):
            if stack < 1:
                return None
            stack -= 1
        elif op == 'HALT':
            if index != len(instructions) - 1 or stack != 0:
                return None
    if not exports:
        return None
    ir = _lower_instructions(instructions, module.constants)
    constants = tuple(_encode_constant(value) for value in module.constants)
    payload = {
        'path': path,
        'source_name': module.source_name,
        'instructions': [item.to_dict() for item in ir],
        'constants': list(constants),
        'exports': exports,
    }
    return _ModuleArtifact(path, module.source_name, ir, constants,
                           tuple(exports), _digest(payload))


def _supported(module: BytecodeModule,
               modules: dict[str, BytecodeModule]) -> bool:
    """Return whether *module* fits the private import prototype."""

    if module.functions:
        return False
    if any(_scalar_type(value) is None for value in module.constants):
        return False
    instructions = module.code.instructions
    if not instructions or instructions[-1].op != 'HALT' \
            or any(item.op == 'HALT' for item in instructions[:-1]):
        return False
    if any(item.op not in _MAIN_OPS for item in instructions):
        return False
    if any(item.op == 'CONST' and not _valid_index(module.constants, item.arg)
           for item in instructions):
        return False

    children: dict[str, _ModuleArtifact] = {}
    for path, child in modules.items():
        artifact = _module_artifact(path, child)
        if artifact is None:
            return False
        children[path] = artifact

    aliases: dict[str, str] = {}
    stack = 0
    env: set[str] = set()
    for index, instruction in enumerate(instructions):
        op = instruction.op
        if op in ('CONST', 'NULL', 'TRUE', 'FALSE'):
            stack += 1
        elif op == 'IMPORT':
            arg = instruction.arg
            if not isinstance(arg, dict):
                return False
            path = arg.get('path')
            alias = arg.get('alias') or Path(str(path)).stem
            if not isinstance(path, str) or path not in children \
                    or not isinstance(alias, str) or not alias \
                    or alias in env or alias in aliases \
                    or alias in {'len', 'str', 'int', 'number', 'upper', 'lower'}:
                return False
            aliases[alias] = path
            env.add(alias)
        elif op == 'LOAD':
            if not isinstance(instruction.arg, str):
                return False
            if instruction.arg in aliases:
                if index + 2 >= len(instructions):
                    return False
                prop = instructions[index + 1]
                consumer = instructions[index + 2]
                if prop.op != 'GET_PROPERTY' or not isinstance(prop.arg, str) \
                        or prop.arg not in children[aliases[instruction.arg]].exports:
                    return False
                if consumer.op not in ('PRINT', 'STORE', 'POP'):
                    return False
                if consumer.op == 'STORE' and (
                        not isinstance(consumer.arg, str)
                        or not consumer.arg or consumer.arg in aliases):
                    return False
            elif instruction.arg in env:
                pass
            else:
                return False
            stack += 1
        elif op == 'GET_PROPERTY':
            previous = instructions[index - 1] if index else None
            if stack < 1 or previous is None or previous.op != 'LOAD' \
                    or previous.arg not in aliases \
                    or not isinstance(instruction.arg, str) \
                    or instruction.arg not in children[aliases[previous.arg]].exports:
                return False
        elif op == 'STORE':
            if not isinstance(instruction.arg, str) or not instruction.arg \
                    or instruction.arg in aliases or stack < 1:
                return False
            env.add(instruction.arg)
            stack -= 1
        elif op in ('PRINT', 'POP'):
            if stack < 1:
                return False
            stack -= 1
        elif op == 'HALT':
            if index != len(instructions) - 1 or stack != 0:
                return False
    return bool(aliases) and stack == 0


def _lower(module: BytecodeModule,
           modules: dict[str, BytecodeModule]) -> _ImportArtifact:
    """Lower *module* to private import IR, or fail closed."""

    if not _supported(module, modules):
        return _ImportArtifact(
            source_name=module.source_name, format=_FORMAT, instructions=(),
            constants=(), modules=(),
            digest=_digest({'format': _FORMAT, 'source_name': module.source_name}),
            supported=False,
        )
    children = tuple(
        artifact for artifact in (
            _module_artifact(path, child)
            for path, child in sorted(modules.items())
        ) if artifact is not None
    )
    instructions = _lower_instructions(module.code.instructions, module.constants)
    constants = tuple(_encode_constant(value) for value in module.constants)
    payload = {
        'format': _FORMAT,
        'source_name': module.source_name,
        'instructions': [item.to_dict() for item in instructions],
        'constants': list(constants),
        'modules': [module.to_dict() for module in children],
    }
    return _ImportArtifact(
        source_name=module.source_name, format=_FORMAT, instructions=instructions,
        constants=constants, modules=children, digest=_digest(payload),
        supported=True,
    )


def _execute_child(artifact: _ModuleArtifact, emit: Callable[[Any], Any],
                   max_instructions: int) -> dict[str, Any]:
    from .vm import VMError

    frame = _NativeFrame({})
    exports: dict[str, Any] = {}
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
                raise VMError(f"Undefined variable '{instruction.arg}'")
            frame.stack.append(frame.env[instruction.arg])
        elif op == 'STORE':
            frame.env[instruction.arg] = frame.stack.pop()
        elif op == 'EXPORT':
            exports[instruction.arg] = frame.env[instruction.arg]
        elif op == 'PRINT':
            emit(frame.stack.pop())
        elif op == 'POP':
            frame.stack.pop()
        elif op == 'HALT':
            frame.halted = True
        else:
            raise NativeError(f'unsupported import child op: {op}')
        frame.ip += 1
    if set(exports) != set(artifact.exports):
        raise NativeError('child export set does not match the lowered artifact')
    if any(_scalar_type(value) is None for value in exports.values()):
        raise NativeError('non-scalar export is outside the prototype')
    return exports


def _execute(artifact: _ImportArtifact, emit: Callable[[Any], Any],
             max_instructions: int) -> tuple[list[Any], Any, int]:
    from .vm import VMError

    children = {module.path: module for module in artifact.modules}
    cache: dict[str, dict[str, Any]] = {}
    loads = 0
    frame = _NativeFrame({})
    count = len(artifact.instructions)
    while not frame.halted and frame.ip < count:
        if frame.steps >= max_instructions:
            raise VMError('VM instruction limit exceeded')
        frame.steps += 1
        instruction = artifact.instructions[frame.ip]
        op = instruction.op
        if op in ('CONST', 'NULL', 'TRUE', 'FALSE'):
            if op == 'CONST':
                frame.stack.append(_decode_constant(instruction.arg))
            else:
                frame.stack.append({'CONST': None, 'NULL': None,
                                    'TRUE': True, 'FALSE': False}[op])
        elif op == 'IMPORT':
            path = instruction.arg['path']
            alias = instruction.arg.get('alias') or Path(path).stem
            if path not in cache:
                if path not in children:
                    raise NativeError(f'unknown import path {path!r}')
                cache[path] = _execute_child(
                    children[path], emit, max_instructions)
                loads += 1
            frame.env[alias] = cache[path]
        elif op == 'LOAD':
            if instruction.arg not in frame.env:
                raise VMError(f"Undefined variable '{instruction.arg}'")
            frame.stack.append(frame.env[instruction.arg])
        elif op == 'GET_PROPERTY':
            value = frame.stack.pop()
            if type(value) is not dict \
                    or not isinstance(instruction.arg, str):
                raise NativeError('GET_PROPERTY outside the import prototype')
            if instruction.arg not in value:
                raise VMError(f"Undefined property '{instruction.arg}'")
            frame.stack.append(value[instruction.arg])
        elif op == 'STORE':
            frame.env[instruction.arg] = frame.stack.pop()
        elif op == 'PRINT':
            emit(frame.stack.pop())
        elif op == 'POP':
            frame.stack.pop()
        elif op == 'HALT':
            frame.halted = True
        else:
            raise NativeError(f'unsupported import prototype op: {op}')
        frame.ip += 1
    result = frame.stack[-1] if frame.stack else None
    return [], result, loads


def _run(module: BytecodeModule, modules: dict[str, BytecodeModule],
         output=None, max_instructions: int = MAX_NATIVE_INSTRUCTIONS) -> dict[str, Any]:
    """Run only the private native-lowering module; never called by the public runtime."""

    artifact = _lower(module, modules)
    if not artifact.supported:
        return {'supported': False, 'output': [], 'result': None,
                'error': 'unsupported-import-prototype',
                'artifact': artifact.to_dict(), 'module_loads': 0}
    emitted = [] if output is None else output
    try:
        _, result, loads = _execute(
            artifact, emitted.append, max_instructions)
    except Exception as exc:
        return {'supported': True, 'output': emitted, 'result': None,
                'error': f'{type(exc).__name__}: {exc}',
                'artifact': artifact.to_dict(), 'module_loads': 0}
    return {'supported': True, 'output': emitted, 'result': result,
            'artifact': artifact.to_dict(), 'module_loads': loads}


def _baseline(module: BytecodeModule, modules: dict[str, BytecodeModule],
              max_instructions: int = MAX_NATIVE_INSTRUCTIONS) -> dict[str, Any]:
    from .vm import VirtualMachine

    output: list[Any] = []
    loader_calls = 0

    def loader(key):
        nonlocal loader_calls
        loader_calls += 1
        name = Path(str(key)).name
        if name not in modules:
            raise KeyError(name)
        return modules[name]

    vm = VirtualMachine(output.append, max_instructions=max_instructions,
                        module_loader=loader)
    result = vm.run(module)
    return {'output': output, 'result': result,
            'instructions': vm.instructions, 'loader_calls': loader_calls,
            'module_cache_keys': sorted(vm.module_cache)}


def _verify(module: BytecodeModule, modules: dict[str, BytecodeModule],
            **kwargs: Any) -> dict[str, Any]:
    """Require identical VM/prototype output, result, and import cache use."""

    artifact = _lower(module, modules)
    candidate = _run(
        module, modules,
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
    baseline = _baseline(module, modules, kwargs.get(
        'max_instructions', MAX_NATIVE_INSTRUCTIONS))
    output_match = baseline['output'] == candidate['output']
    result_match = baseline['result'] == candidate['result']
    cache_match = baseline['loader_calls'] == candidate['module_loads']
    ok = ('error' not in candidate and output_match and result_match
          and cache_match)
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
        'import_cache_match': cache_match,
    }


def _report(module: BytecodeModule, modules: dict[str, BytecodeModule],
            **kwargs: Any) -> dict[str, Any]:
    """Return a deterministic, explicitly private R3b-9 report."""

    artifact = _lower(module, modules)
    parity = _verify(module, modules, **kwargs)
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
        'policy': ('private import prototype with an in-memory loader; no '
                   'native binary, no filesystem module resolution'),
    }
