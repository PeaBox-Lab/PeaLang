"""Private R3b-2 collection/index lowering prototype.

This module is deliberately private: its filename starts with an underscore, so
it is not part of the frozen public API snapshot, and it is not registered in
any analysis namespace. It prototypes list/dict/index/property lowering and
parity without changing the public native backend. Programs using these ops
still fall back to the standard VM on every public path.

This is not a complete native runtime. It creates no evidence, no approval, and
no GA claim. It exists to test the next increment of native semantics safely.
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
    _NativeFrame,
    _binary,
    _c_literal,
    _c_string,
    _decode_constant,
    _encode_constant,
    _standard_run,
    native_supported,
)

_FORMAT = 'pea-native-collection-prototype-v1'
_COLLECTION_OPS = (
    'LIST', 'DICT', 'GET_INDEX', 'GET_PROPERTY', 'SET_INDEX', 'SET_PROPERTY',
)
_COLLECTION_OP_SET = frozenset(_COLLECTION_OPS)
_ALLOWED_OPS = frozenset(NATIVE_OPS) | _COLLECTION_OP_SET
_OP_IDS = {
    name: index + 1
    for index, name in enumerate((*NATIVE_OPS, *_COLLECTION_OPS))
}
_MAX_LIST_ITEMS = 64
_MAX_DICT_PAIRS = 32
_MAX_HEAP_LISTS = 64
_MAX_HEAP_DICTS = 64
_MAX_REPR = 4096


@dataclass(frozen=True)
class _PrototypeArtifact:
    """A private IR artifact for collection programs."""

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


def _supported(module: BytecodeModule) -> bool:
    """Return whether *module* fits the private collection prototype."""

    if any(function.instructions for function in module.functions.values()):
        return False
    saw_collection = False
    for instruction in module.code.instructions:
        if instruction.op not in _ALLOWED_OPS:
            return False
        if instruction.op in _COLLECTION_OP_SET:
            saw_collection = True
        if instruction.op == 'CONST' and not _valid_constant_index(
                module.constants, instruction.arg):
            return False
        if instruction.op in ('LIST', 'DICT'):
            if (not isinstance(instruction.arg, int)
                    or isinstance(instruction.arg, bool)):
                return False
            if instruction.op == 'LIST' and not 0 <= instruction.arg <= _MAX_LIST_ITEMS:
                return False
            if instruction.op == 'DICT' and not 0 <= instruction.arg <= _MAX_DICT_PAIRS:
                return False
        if (instruction.op in ('GET_PROPERTY', 'SET_PROPERTY')
                and not isinstance(instruction.arg, str)):
            return False
    return saw_collection and all(
        _encode_constant(value) is not None for value in module.constants)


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


def _lower(module: BytecodeModule) -> _PrototypeArtifact:
    """Lower *module* to the private collection IR, or fail closed."""

    if not _supported(module):
        return _PrototypeArtifact(
            source_name=module.source_name, format=_FORMAT,
            instructions=(), constants=(),
            digest=_digest(module.source_name, (), ()), supported=False,
        )
    instructions: list[NativeInstruction] = []
    constants: list[dict[str, Any]] = []
    for value in module.constants:
        encoded = _encode_constant(value)
        assert encoded is not None
        constants.append(encoded)
    for instruction in module.code.instructions:
        op = instruction.op
        if op == 'CONST':
            arg: Any = _encode_constant(module.constants[instruction.arg])
        elif op in ('LOAD', 'STORE', 'GET_PROPERTY', 'SET_PROPERTY'):
            arg = str(instruction.arg)
        elif op in ('JUMP', 'JUMP_IF_FALSE', 'LIST', 'DICT'):
            arg = int(instruction.arg)
        else:
            arg = None
        instructions.append(NativeInstruction(op, arg, instruction.line))
    ir = tuple(instructions)
    encoded_constants = tuple(constants)
    return _PrototypeArtifact(
        source_name=module.source_name, format=_FORMAT, instructions=ir,
        constants=encoded_constants,
        digest=_digest(module.source_name, ir, encoded_constants),
        supported=True,
    )


def _collection_get(target: Any, key: Any, line: int) -> Any:
    from .vm import VMError

    if isinstance(target, list):
        if not isinstance(key, (int, bool)):
            raise NativeError(f'list index must be an integer at line {line}')
        try:
            return target[key]
        except Exception as exc:
            raise VMError(str(exc)) from exc
    if isinstance(target, dict):
        try:
            return target[key]
        except Exception as exc:
            raise VMError(str(exc)) from exc
    raise NativeError(f'GET_INDEX requires a list or dict at line {line}')


def _collection_set(target: Any, key: Any, value: Any, line: int) -> None:
    from .vm import VMError

    if isinstance(target, list):
        if not isinstance(key, (int, bool)):
            raise NativeError(f'list index must be an integer at line {line}')
        try:
            target[key] = value
        except Exception as exc:
            raise VMError(str(exc)) from exc
        return
    if isinstance(target, dict):
        try:
            target[key] = value
        except Exception as exc:
            raise VMError(str(exc)) from exc
        return
    raise NativeError(f'SET_INDEX requires a list or dict at line {line}')


def _execute(artifact: _PrototypeArtifact, frame: _NativeFrame,
             max_instructions: int, emit: Callable[[Any], Any]) -> None:
    """Execute private collection IR against Python values for parity checks."""

    from .vm import VMError

    if not artifact.supported:
        raise NativeError('unsupported collection prototype artifact')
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
            frame.stack.append(_collection_get(target, key, instruction.line))
        elif op == 'SET_INDEX':
            value = frame.stack.pop()
            key = frame.stack.pop()
            target = frame.stack.pop()
            _collection_set(target, key, value, instruction.line)
        elif op == 'GET_PROPERTY':
            target = frame.stack.pop()
            if not isinstance(target, dict):
                raise NativeError(
                    f'GET_PROPERTY requires a dict at line {instruction.line}')
            try:
                frame.stack.append(target[instruction.arg])
            except Exception as exc:
                raise VMError(str(exc)) from exc
        elif op == 'SET_PROPERTY':
            value = frame.stack.pop()
            target = frame.stack.pop()
            if not isinstance(target, dict):
                raise NativeError(
                    f'SET_PROPERTY requires a dict at line {instruction.line}')
            target[instruction.arg] = value
        elif op == 'HALT':
            frame.halted = True
        else:
            raise NativeError(f'unsupported collection prototype op: {op}')
        frame.ip += 1


def _run(module: BytecodeModule, output=None,
         max_instructions: int = MAX_NATIVE_INSTRUCTIONS) -> dict[str, Any]:
    """Run only the private native-lowering module; never called by the public runtime."""

    artifact = _lower(module)
    if not artifact.supported:
        return {'supported': False, 'output': [], 'result': None,
                'error': 'unsupported-collection-prototype',
                'artifact': artifact.to_dict()}
    emitted = [] if output is None else output
    frame = _NativeFrame({})
    try:
        _execute(artifact, frame, max_instructions, emitted.append)
    except Exception as exc:
        return {'supported': True, 'output': emitted, 'result': None,
                'error': f'{type(exc).__name__}: {exc}',
                'artifact': artifact.to_dict()}
    return {'supported': True, 'output': emitted, 'result': None,
            'artifact': artifact.to_dict()}


def _verify(module: BytecodeModule, **kwargs: Any) -> dict[str, Any]:
    """Require identical VM and private-prototype output."""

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
    """Return a deterministic, explicitly private R3b-2 report."""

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
        'policy': 'private native-lowering module; not wired into the public native path',
    }


_C_RUNTIME = r'''
typedef struct { int tag; long long i; double d; const char *s; } PeaValue;
typedef struct { int op; int tag; long long i; double d; const char *s; int line; } NativeIns;
enum { %OPS% };
#define LIST_CAP %LIST_CAP%
#define DICT_CAP %DICT_CAP%
#define ITEM_CAP %ITEM_CAP%
#define KEY_CAP %KEY_CAP%
#define REPR_CAP %REPR_CAP%
#define PEA_NULL ((PeaValue){0,0,0,0})
#define PEA_INT(x) ((PeaValue){1,(long long)(x),0,0})
#define PEA_FLOAT(x) ((PeaValue){2,0,(double)(x),0})
#define PEA_BOOL(x) ((PeaValue){3,(long long)(x),0,0})
#define PEA_STR(x) ((PeaValue){4,0,0,(x)})
#define PEA_LIST(x) ((PeaValue){5,(long long)(x),0,0})
#define PEA_DICT(x) ((PeaValue){6,(long long)(x),0,0})
typedef struct { PeaValue items[ITEM_CAP]; int n; } PeaList;
typedef struct { PeaValue keys[KEY_CAP]; PeaValue values[KEY_CAP]; int n; } PeaDict;
static PeaList HEAP_LISTS[LIST_CAP];
static PeaDict HEAP_DICTS[DICT_CAP];
static int LIST_COUNT = 0;
static int DICT_COUNT = 0;
static int pea_equal(PeaValue a, PeaValue b);
static void pea_repr(PeaValue v, char *out, size_t cap);
static double pea_num(PeaValue v) { return v.tag == 1 ? (double)v.i : v.d; }
static double pea_scalar_num(PeaValue v) { return (v.tag == 1 || v.tag == 3) ? (double)v.i : v.d; }
static void pea_puts(char *out, size_t cap, const char *text) {
  size_t used = strlen(out);
  if (used >= cap - 1) return;
  strncat(out, text, cap - used - 1);
}
static void pea_putc(char *out, size_t cap, char ch) {
  size_t used = strlen(out);
  if (used >= cap - 1) return;
  out[used] = ch; out[used + 1] = '\0';
}
static int pea_key_equal(PeaValue a, PeaValue b) {
  if ((a.tag == 1 || a.tag == 2 || a.tag == 3) &&
      (b.tag == 1 || b.tag == 2 || b.tag == 3))
    return pea_scalar_num(a) == pea_scalar_num(b);
  if (a.tag != b.tag) return 0;
  if (a.tag == 0) return 1;
  if (a.tag == 4) return strcmp(a.s ? a.s : "", b.s ? b.s : "") == 0;
  return 0;
}
static int pea_dict_find(PeaDict *dict, PeaValue key) {
  int k;
  for (k = 0; k < dict->n; k++) if (pea_key_equal(dict->keys[k], key)) return k;
  return -1;
}
static int pea_dict_set(PeaDict *dict, PeaValue key, PeaValue value) {
  int found, k;
  if (key.tag >= 5) return -1;
  found = pea_dict_find(dict, key);
  if (found >= 0) { dict->values[found] = value; return 0; }
  if (dict->n >= KEY_CAP) return -1;
  k = dict->n++; dict->keys[k] = key; dict->values[k] = value; return 0;
}
static int pea_list_index(PeaValue key, int size) {
  long long index;
  if (key.tag != 1 && key.tag != 3) return -1;
  index = key.i;
  if (index < 0) index += size;
  if (index < 0 || index >= size) return -1;
  return (int)index;
}
static int pea_truth(PeaValue v) {
  if (v.tag == 0) return 0;
  if (v.tag == 4) return v.s && v.s[0] != '\0';
  if (v.tag == 5) return v.i >= 0 && v.i < LIST_CAP && HEAP_LISTS[v.i].n != 0;
  if (v.tag == 6) return v.i >= 0 && v.i < DICT_CAP && HEAP_DICTS[v.i].n != 0;
  return v.tag == 2 ? v.d != 0.0 : v.i != 0;
}
static int pea_equal(PeaValue a, PeaValue b) {
  int k, idx;
  if (a.tag == 5 && b.tag == 5 && a.i >= 0 && a.i < LIST_CAP && b.i >= 0 && b.i < LIST_CAP) {
    PeaList *x = &HEAP_LISTS[a.i]; PeaList *y = &HEAP_LISTS[b.i];
    if (x->n != y->n) return 0;
    for (k = 0; k < x->n; k++) if (!pea_equal(x->items[k], y->items[k])) return 0;
    return 1;
  }
  if (a.tag == 6 && b.tag == 6 && a.i >= 0 && a.i < DICT_CAP && b.i >= 0 && b.i < DICT_CAP) {
    PeaDict *x = &HEAP_DICTS[a.i]; PeaDict *y = &HEAP_DICTS[b.i];
    if (x->n != y->n) return 0;
    for (k = 0; k < x->n; k++) {
      idx = pea_dict_find(y, x->keys[k]);
      if (idx < 0 || !pea_equal(x->values[k], y->values[idx])) return 0;
    }
    return 1;
  }
  if (a.tag == 4 && b.tag == 4) return strcmp(a.s ? a.s : "", b.s ? b.s : "") == 0;
  if (a.tag == 0 || b.tag == 0) return a.tag == b.tag;
  if ((a.tag == 1 || a.tag == 2 || a.tag == 3) &&
      (b.tag == 1 || b.tag == 2 || b.tag == 3))
    return pea_scalar_num(a) == pea_scalar_num(b);
  return a.tag == b.tag;
}
static PeaValue pea_binary(int op, PeaValue a, PeaValue b) {
  double x = pea_num(a), y = pea_num(b);
  if (op == OP_ADD && a.tag == 4 && b.tag == 4) {
    size_t n = strlen(a.s ? a.s : "") + strlen(b.s ? b.s : "") + 1;
    char *buf = (char *)malloc(n);
    if (!buf) return PEA_NULL;
    strcpy(buf, a.s ? a.s : ""); strcat(buf, b.s ? b.s : "");
    return PEA_STR(buf);
  }
  switch (op) {
    case OP_ADD: return a.tag == 1 && b.tag == 1 ? PEA_INT(a.i + b.i) : PEA_FLOAT(x + y);
    case OP_SUB: return a.tag == 1 && b.tag == 1 ? PEA_INT(a.i - b.i) : PEA_FLOAT(x - y);
    case OP_MUL: return a.tag == 1 && b.tag == 1 ? PEA_INT(a.i * b.i) : PEA_FLOAT(x * y);
    case OP_DIV: return PEA_FLOAT(x / y);
    case OP_MOD: return a.tag == 1 && b.tag == 1 ? PEA_INT(a.i % b.i) : PEA_FLOAT(fmod(x, y));
    case OP_EQ: return PEA_BOOL(pea_equal(a, b));
    case OP_NE: return PEA_BOOL(!pea_equal(a, b));
    case OP_LT: return PEA_BOOL(x < y);
    case OP_LE: return PEA_BOOL(x <= y);
    case OP_GT: return PEA_BOOL(x > y);
    case OP_GE: return PEA_BOOL(x >= y);
    default: return PEA_NULL;
  }
}
static void pea_repr(PeaValue v, char *out, size_t cap) {
  char part[REPR_CAP];
  size_t index;
  out[0] = '\0';
  if (v.tag == 0) { pea_puts(out, cap, "None"); return; }
  if (v.tag == 1) { snprintf(out, cap, "%lld", v.i); return; }
  if (v.tag == 2) { snprintf(out, cap, "%.17g", v.d); return; }
  if (v.tag == 3) { pea_puts(out, cap, v.i ? "True" : "False"); return; }
  if (v.tag == 4) {
    const char *text = v.s ? v.s : "";
    pea_putc(out, cap, '\'');
    for (index = 0; text[index]; index++) {
      if (text[index] == '\'' || text[index] == '\\') pea_putc(out, cap, '\\');
      if (text[index] == '\n') { pea_puts(out, cap, "\\n"); continue; }
      pea_putc(out, cap, text[index]);
    }
    pea_putc(out, cap, '\'');
    return;
  }
  if (v.tag == 5 && v.i >= 0 && v.i < LIST_CAP) {
    PeaList *list = &HEAP_LISTS[v.i];
    pea_puts(out, cap, "[");
    for (index = 0; index < (size_t)list->n; index++) {
      if (index) pea_puts(out, cap, ", ");
      part[0] = '\0'; pea_repr(list->items[index], part, sizeof(part));
      pea_puts(out, cap, part);
    }
    pea_puts(out, cap, "]");
    return;
  }
  if (v.tag == 6 && v.i >= 0 && v.i < DICT_CAP) {
    PeaDict *dict = &HEAP_DICTS[v.i];
    pea_puts(out, cap, "{");
    for (index = 0; index < (size_t)dict->n; index++) {
      if (index) pea_puts(out, cap, ", ");
      part[0] = '\0'; pea_repr(dict->keys[index], part, sizeof(part));
      pea_puts(out, cap, part); pea_puts(out, cap, ": ");
      part[0] = '\0'; pea_repr(dict->values[index], part, sizeof(part));
      pea_puts(out, cap, part);
    }
    pea_puts(out, cap, "}");
    return;
  }
  pea_puts(out, cap, "<unknown>");
}
static void pea_print(PeaValue v) {
  char buf[REPR_CAP];
  if (v.tag == 4) printf("%s\n", v.s ? v.s : "");
  else if (v.tag == 5 || v.tag == 6) { pea_repr(v, buf, sizeof(buf)); printf("%s\n", buf); }
  else if (v.tag == 0) printf("None\n");
  else if (v.tag == 1) printf("%lld\n", v.i);
  else if (v.tag == 2) printf("%.17g\n", v.d);
  else if (v.tag == 3) printf("%s\n", v.i ? "True" : "False");
  else printf("<unknown>\n");
}
static const NativeIns CODE[] = {
%CODE%
};
int main(void) {
  PeaValue stack[512]; PeaValue vals[64]; const char *names[64];
  int sp = 0, nv = 0, pc = 0, steps = 0, k, found, index, size, pairs;
  while (pc >= 0 && pc < (int)(sizeof(CODE) / sizeof(CODE[0])) && steps < %MAXSTEPS%) {
    NativeIns in = CODE[pc++]; steps++;
    PeaValue a, b, v, key, target, value;
    switch (in.op) {
      case OP_CONST:
        if (in.tag == 0) v = PEA_NULL;
        else if (in.tag == 1) v = PEA_INT(in.i);
        else if (in.tag == 2) v = PEA_FLOAT(in.d);
        else if (in.tag == 3) v = PEA_BOOL(in.i);
        else v = PEA_STR(in.s);
        stack[sp++] = v; break;
      case OP_NULL: stack[sp++] = PEA_NULL; break;
      case OP_TRUE: stack[sp++] = PEA_BOOL(1); break;
      case OP_FALSE: stack[sp++] = PEA_BOOL(0); break;
      case OP_LOAD:
        found = 0;
        for (k = 0; k < nv; k++) if (!strcmp(names[k], in.s)) { stack[sp++] = vals[k]; found = 1; break; }
        if (!found) return 2;
        break;
      case OP_STORE:
        v = stack[--sp]; found = 0;
        for (k = 0; k < nv; k++) if (!strcmp(names[k], in.s)) { vals[k] = v; found = 1; break; }
        if (!found) { names[nv] = in.s; vals[nv++] = v; }
        break;
      case OP_POP: sp--; break;
      case OP_PRINT: pea_print(stack[--sp]); break;
      case OP_NEG: stack[sp - 1] = stack[sp - 1].tag == 1 ? PEA_INT(-stack[sp - 1].i) : PEA_FLOAT(-pea_num(stack[sp - 1])); break;
      case OP_NOT: v = stack[--sp]; stack[sp++] = PEA_BOOL(!pea_truth(v)); break;
      case OP_ADD: case OP_SUB: case OP_MUL: case OP_DIV: case OP_MOD:
      case OP_EQ: case OP_NE: case OP_LT: case OP_LE: case OP_GT: case OP_GE:
        b = stack[--sp]; a = stack[--sp]; stack[sp++] = pea_binary(in.op, a, b); break;
      case OP_JUMP: pc = (int)in.i; break;
      case OP_JUMP_IF_FALSE: v = stack[--sp]; if (!pea_truth(v)) pc = (int)in.i; break;
      case OP_LIST:
        size = (int)in.i;
        if (size < 0 || size > ITEM_CAP || LIST_COUNT >= LIST_CAP || sp < size) return 4;
        v = PEA_LIST(LIST_COUNT);
        HEAP_LISTS[LIST_COUNT].n = size;
        for (k = size - 1; k >= 0; k--) HEAP_LISTS[LIST_COUNT].items[k] = stack[--sp];
        LIST_COUNT++; stack[sp++] = v; break;
      case OP_DICT:
        pairs = (int)in.i;
        if (pairs < 0 || pairs > KEY_CAP || DICT_COUNT >= DICT_CAP || sp < pairs * 2) return 4;
        {
          PeaValue items[ITEM_CAP];
          for (k = pairs * 2 - 1; k >= 0; k--) items[k] = stack[--sp];
          v = PEA_DICT(DICT_COUNT);
          HEAP_DICTS[DICT_COUNT].n = 0;
          for (k = 0; k < pairs; k++) if (pea_dict_set(&HEAP_DICTS[DICT_COUNT], items[2 * k], items[2 * k + 1]) != 0) return 5;
          DICT_COUNT++; stack[sp++] = v;
        }
        break;
      case OP_GET_INDEX:
        key = stack[--sp]; target = stack[--sp];
        if (target.tag == 5 && target.i >= 0 && target.i < LIST_CAP) {
          index = pea_list_index(key, HEAP_LISTS[target.i].n);
          if (index < 0) return 5;
          stack[sp++] = HEAP_LISTS[target.i].items[index];
        } else if (target.tag == 6 && target.i >= 0 && target.i < DICT_CAP) {
          index = pea_dict_find(&HEAP_DICTS[target.i], key);
          if (index < 0) return 5;
          stack[sp++] = HEAP_DICTS[target.i].values[index];
        } else return 5;
        break;
      case OP_SET_INDEX:
        value = stack[--sp]; key = stack[--sp]; target = stack[--sp];
        if (target.tag == 5 && target.i >= 0 && target.i < LIST_CAP) {
          index = pea_list_index(key, HEAP_LISTS[target.i].n);
          if (index < 0) return 5;
          HEAP_LISTS[target.i].items[index] = value;
        } else if (target.tag == 6 && target.i >= 0 && target.i < DICT_CAP) {
          if (pea_dict_set(&HEAP_DICTS[target.i], key, value) != 0) return 5;
        } else return 5;
        break;
      case OP_GET_PROPERTY:
        target = stack[--sp];
        if (target.tag != 6 || target.i < 0 || target.i >= DICT_CAP) return 5;
        key = PEA_STR(in.s);
        index = pea_dict_find(&HEAP_DICTS[target.i], key);
        if (index < 0) return 5;
        stack[sp++] = HEAP_DICTS[target.i].values[index]; break;
      case OP_SET_PROPERTY:
        value = stack[--sp]; target = stack[--sp];
        if (target.tag != 6 || target.i < 0 || target.i >= DICT_CAP) return 5;
        key = PEA_STR(in.s);
        if (pea_dict_set(&HEAP_DICTS[target.i], key, value) != 0) return 5;
        break;
      case OP_HALT: return 0;
      default: return 3;
    }
  }
  return 0;
}
'''


def _c_source(artifact: _PrototypeArtifact) -> str:
    """Emit private C source for the collection prototype only."""

    if not artifact.supported:
        return ''
    ops = ', '.join(f'OP_{name}={value}'
                    for name, value in _OP_IDS.items())
    code_lines: list[str] = []
    for instruction in artifact.instructions:
        tag, ival, dval, sval = 0, 0, '0.0', 'NULL'
        if instruction.op == 'CONST':
            tag, ival, dval, sval = _c_literal(instruction.arg)
        elif instruction.op in ('LOAD', 'STORE', 'GET_PROPERTY', 'SET_PROPERTY'):
            sval = _c_string(str(instruction.arg))
        elif instruction.op in ('JUMP', 'JUMP_IF_FALSE', 'LIST', 'DICT'):
            ival = int(instruction.arg)
        code_lines.append(
            f'  {{OP_{instruction.op}, {tag}, {ival}, {dval}, {sval}, {instruction.line}}},')
    runtime = (_C_RUNTIME.replace('%OPS%', ops)
               .replace('%CODE%', '\n'.join(code_lines))
               .replace('%MAXSTEPS%', str(MAX_NATIVE_INSTRUCTIONS))
               .replace('%LIST_CAP%', str(_MAX_HEAP_LISTS))
               .replace('%DICT_CAP%', str(_MAX_HEAP_DICTS))
               .replace('%ITEM_CAP%', str(_MAX_LIST_ITEMS))
               .replace('%KEY_CAP%', str(_MAX_DICT_PAIRS))
               .replace('%REPR_CAP%', str(_MAX_REPR)))
    return ('/* PeaLang R3b-2 private collection prototype */\n'
            '#include <stdio.h>\n#include <stdlib.h>\n'
            '#include <string.h>\n#include <math.h>\n' + runtime)
