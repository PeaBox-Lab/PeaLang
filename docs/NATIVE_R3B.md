# R3b native runtime — subset build

The core unfreeze decision for R3b was granted by the user on 2026-11-30. It
permits R3b work to change the 3.0 core if a phase needs to. R3b-1 deliberately
does **not** do that: the frozen digest, public API snapshot, `SECTIONS`, and
release metrics stay unchanged.

This phase is **not a full native runtime** and is not a full R3b runtime. It builds
a real native executable for the small fast-interpreter subset already covered
by `pealang.native_backend`. Programs with calls, imports, exceptions, modules,
or the current `hello.pea` example still fall back to the Python VM and are not
claimed as native.

## Build

Install the pinned compiler package and build the subset example:

```bash
python -m pip install ziglang==0.13.0
python scripts/build_native_binary.py
```

The script:

1. compiles `examples/native/loop.pea` to the existing `pea-native-ir-v1`;
2. emits the existing C source artifact;
3. compiles it with `python -m ziglang cc -O2` into `build/native-r3b/loop`
   (`loop.exe` on Windows);
4. runs the binary with an empty `PATH` and compares its output to the Python VM;
5. scans the binary for `libpython`, `python3`, `PyInstaller`, and `pyi-` markers;
6. writes PASS evidence only when compilation, execution, parity, and the marker
   scan all succeed.

Run it directly with no Python on `PATH`:

```bat
build\native-r3b\loop.exe
```

```bash
./build/native-r3b/loop
```

Expected output is `0`, `1`, `2`.

## Evidence

`reports/native-r3b/loop-native.json` contains real command records, source and
binary hashes, the C source hash, compiler version, native artifact digest, and
parity output. It always includes:

- `status: PASS` only after a real build and run;
- `ga_status: NO-GO`;
- `native_status: SUBSET-NATIVE`;
- `r3b_complete: false`;
- `python_marker_scan.markers: []`;
- `native_execution_environment.PATH: ""`.

The marker scan is a byte scan for known CPython/PyInstaller markers. It is not a
full dependency or provenance audit. A native binary can still be wrong,
incomplete, or unsuitable for release. No approval or GA claim is created here.

Unsupported programs fail closed: the script removes stale binary and evidence
files and reports `status: FAIL` with `reason: unsupported-native-subset`.

## R3b-2: private collection/index prototype

R3b-2 adds `pealang/_r3b_collection_prototype.py`, a private module that is not
in the public API snapshot or any analysis namespace. It lowers `LIST`, `DICT`,
`GET_INDEX`, `GET_PROPERTY`, `SET_INDEX`, and `SET_PROPERTY` into a separate
`pea-native-collection-prototype-v1` IR, checks Python VM parity, and emits a
private C source artifact. The public native path continues to fall back to the
VM for these programs; no public backend version, `NATIVE_FORMAT`, snapshot, or
frozen digest changed.

Build the real prototype binary:

```bash
python scripts/build_native_collection_prototype.py
```

The builder compiles `examples/native/collections.pea` with `ziglang==0.13.0`,
runs it with an empty `PATH`, and compares its output to the Python VM. It writes
`reports/native-r3b/collections-native.json` only when the private parity check,
native parity check, and Python-marker scan all pass. The evidence says:

- `status: PASS` only after a real build and run;
- `native_status: COLLECTION-PROTOTYPE`;
- `ga_status: NO-GO`;
- `r3b_complete: false`;
- `public_native.public_runtime_mode: "vm"`;
- `native_execution_environment.PATH: ""`;
- `python_marker_scan.markers: []`.

Unsupported programs and non-dict property access fail closed. The prototype
remains private and incomplete: calls, imports, exceptions, iterators, async,
resource scopes, and stdlib bindings are still outside it.

## R3b-3: private call/return prototype

R3b-3 adds `pealang/_r3b_call_prototype.py`, a private module that lowers
`FUNCTION`, `CALL`, and `RETURN` into `pea-native-call-prototype-v1`. It is not
in the public API snapshot or any analysis namespace. This phase produces
no native binary. It checks the standard VM and the private native-lowering module on
recursion, literal defaults, and closure capture before writing evidence.

Run the check:

```bash
python scripts/verify_native_call_prototype.py
```

It executes `examples/native/calls.pea` on both runtimes and writes
`reports/native-r3b/calls-call.json` only when output and result match. The
evidence says:

- `status: PASS` only after both real executions;
- `native_status: CALL-PROTOTYPE`;
- `ga_status: NO-GO`;
- `r3b_complete: false`;
- `no_native_binary: true`;
- `public_native.public_runtime_mode: "vm"`.

Host calls, imports, exceptions, iterators, async, resource scopes, and stdlib
bindings remain outside this prototype. The public native path still falls back
to the VM for function programs.

## R3b-4: private iterator/for-loop prototype

R3b-4 adds `pealang/_r3b_iterator_prototype.py`, a private module that lowers
`ITER`, `ITER_NEXT`, and `CLOSE_ITER` into `pea-native-iterator-prototype-v1`.
It is not in the public API snapshot or any analysis namespace. This phase
produces no native binary. It checks the standard VM and the private native-lowering module
on list, dict, and printable ASCII string sources, including `break` and
`continue` cleanup, before writing evidence.

Run the check:

```bash
python scripts/verify_native_iterator_prototype.py
```

It executes `examples/native/iterators.pea` on both runtimes and writes
`reports/native-r3b/iterators-iter.json` only when output, result, and iterator
cleanup match. The evidence says:

- `status: PASS` only after both real executions;
- `native_status: ITERATOR-PROTOTYPE`;
- `ga_status: NO-GO`;
- `r3b_complete: false`;
- `no_native_binary: true`;
- `iterator_cleanup.open: 0`;
- `public_native.public_runtime_mode: "vm"`.

Calls, host iterators, imports, exceptions, async, resource scopes, and stdlib
bindings remain outside this prototype. The public native path still falls back
to the VM for iterator programs.

## R3b-5: private string-throw/catch prototype

R3b-5 adds `pealang/_r3b_throw_prototype.py`, a private module that lowers
module-level string-constant `RAISE` with untyped, unbound `PUSH_HANDLER` and
`POP_HANDLER` into `pea-native-throw-prototype-v1`. It is not in the public API
snapshot or any analysis namespace. This phase produces no native binary. It
checks the standard VM and the private native-lowering module on catch control flow and
handler cleanup before writing evidence.

Run the check:

```bash
python scripts/verify_native_throw_prototype.py
```

It executes `examples/native/exceptions.pea` on both runtimes and writes
`reports/native-r3b/exceptions-throw.json` only when output, result, and handler
cleanup match. The evidence says:

- `status: PASS` only after both real executions;
- `native_status: THROW-PROTOTYPE`;
- `ga_status: NO-GO`;
- `r3b_complete: false`;
- `no_native_binary: true`;
- `handler_cleanup.handlers_open: 0`;
- `public_native.public_runtime_mode: "vm"`.

Structured error values, bound or typed catch, `finally`, nested handlers,
rethrow, calls, collections, iterators, imports, async, resource scopes, and
stdlib bindings remain outside this prototype. The public native path still
supports exception programs via R3b native dispatch.

## R3b-6: private structured-error/catch prototype

R3b-6 adds `pealang/_r3b_structured_error_prototype.py`, a private module that
lowers module-level `error(...)` construction, typed or untyped catch binding,
and stable-field reads into `pea-native-structured-error-prototype-v1`. It is
not in the public API snapshot or any analysis namespace. This phase produces
no native binary. It reuses the real `build_error`, `error_value_from_raw`, and
`matches_error` helpers so typed dispatch follows the VM rather than a local
approximation.

Run the check:

```bash
python scripts/verify_native_structured_error_prototype.py
```

It executes `examples/native/structured_errors.pea` on both runtimes and writes
`reports/native-r3b/structured-errors-error.json` only when output, result, and
handler cleanup match. The evidence says:

- `status: PASS` only after both real executions;
- `native_status: ERROR-PROTOTYPE`;
- `ga_status: NO-GO`;
- `r3b_complete: false`;
- `no_native_binary: true`;
- `handler_cleanup.handlers_open: 0`;
- `public_native.public_runtime_mode: "vm"`.

`finally`, rethrow, nested handlers, full record printing, non-stable error
fields, arbitrary host calls, context values, calls, collections, iterators,
imports, async, resource scopes, and stdlib bindings remain outside this
prototype. The public native path still falls back to the VM for structured
exception programs.

## R3b-7: private normal-exit resource-scope prototype

R3b-7 adds `pealang/_r3b_resource_scope_prototype.py`, a private module that
lowers module-level, straight-line `using` blocks into
`pea-native-resource-scope-prototype-v1`. It is not in the public API snapshot
or any analysis namespace. This phase produces no native binary. It reuses the
real `ResourceScopeManager` and `dispose` helpers, and runs both the standard VM
and the private native-lowering module with fresh deterministic resource objects.

Run the check:

```bash
python scripts/verify_native_resource_scope_prototype.py
```

It executes `examples/native/resource_scopes.pea` on both runtimes and writes
`reports/native-r3b/resource-scopes-using.json` only when output, result, scope
history, and cleanup logs match. The evidence says:

- `status: PASS` only after both real executions;
- `native_status: SCOPE-PROTOTYPE`;
- `ga_status: NO-GO`;
- `r3b_complete: false`;
- `no_native_binary: true`;
- `scope_cleanup.active: []`;
- `scope_cleanup.dispose_log: ["close inner", "close outer"]`;
- `public_native.public_runtime_mode: "vm"`.

Branches out of scopes, exception unwinding, `finally`, calls, collections,
iterators, imports, async, the `scopes` host namespace, duplicate active scope
names, and printing resource objects remain outside this prototype. The public
native path still falls back to the VM for `using` programs.

## R3b-8: private scalar-binding prototype

R3b-8 adds `pealang/_r3b_scalar_bindings_prototype.py`, a private module that
lowers module-level one-argument calls to the six scalar VM host builtins
`len`, `str`, `int`, `number`, `upper`, and `lower` into
`pea-native-scalar-bindings-prototype-v1`. It is not in the public API snapshot
or any analysis namespace. This phase produces no native binary. It mirrors the
VM's builtin injection and `CALL` dispatch, but admits only statically known
scalar operands, arity `1`, and a `LOAD`/operand/`CALL` shape with no nested
host calls.

Run the check:

```bash
python scripts/verify_native_scalar_bindings_prototype.py
```

It executes `examples/native/scalar_bindings.pea` on both runtimes and writes
`reports/native-r3b/scalar-bindings-call.json` only when output and result match.
The evidence says:

- `status: PASS` only after both real executions;
- `native_status: SCALAR-BINDINGS-PROTOTYPE`;
- `ga_status: NO-GO`;
- `r3b_complete: false`;
- `no_native_binary: true`;
- `public_native.public_runtime_mode: "vm"`.

Collections, iterators, exceptions, handlers, scopes, imports, async, branches,
binary operations, user functions, collection arguments, string-to-number
parsing, non-ASCII text, non-finite floats, unknown builtins, nested host calls,
bare callable exposure, callable aliasing, and wrong arity remain outside this
prototype. The public native path still falls back to the VM for builtin-call
programs.

## R3b-9: private import/module prototype

R3b-9 adds `pealang/_r3b_import_prototype.py`, a private module that lowers
module-level `IMPORT`, `EXPORT`, and exported scalar `GET_PROPERTY` reads into
`pea-native-import-prototype-v1`. It is not in the public API snapshot or any
analysis namespace. This phase produces no native binary. Child modules are
supplied through an in-memory loader, so neither runtime performs filesystem
module resolution. It checks real VM parity for output, result, and import cache
use before writing evidence.

Run the check:

```bash
python scripts/verify_native_import_prototype.py
```

It executes `examples/native/imports.pea` with `examples/native/imports_lib.pea`
on both runtimes and writes `reports/native-r3b/imports-module.json` only when
output, result, and loader/cache counts match. The evidence says:

- `status: PASS` only after both real executions;
- `native_status: IMPORT-PROTOTYPE`;
- `ga_status: NO-GO`;
- `r3b_complete: false`;
- `no_native_binary: true`;
- `candidate.module_loads: 1` for two aliases of the same module;
- `public_native.public_runtime_mode: "vm"`.

Nested imports, functions, calls, collections, iterators, exceptions, handlers,
scopes, async, branches, binary operations, import manifests, resolver rules,
and physical file resolution remain outside this prototype. The public native backend still falls back to the VM for module programs that require external module maps.

## R3b-10: private append host-call prototype

R3b-10 adds `pealang/_r3b_append_prototype.py`, a private module that lowers
module-level `append(list, value)` calls into `pea-native-append-prototype-v1`.
It is not in the public API snapshot or any analysis namespace. This phase
produces no native binary. It mirrors the VM's `append` builtin --
`lambda a, x: (a.append(x) or a)` -- and admits only list receivers, exactly two
arguments, and strict call-shape validation.

Run the check:

```bash
python scripts/verify_native_append_prototype.py
```

It executes `examples/native/append.pea` on both runtimes and writes
`reports/native-r3b/append-module.json` only when output and result match. The
evidence says:

- `status: PASS` only after both real executions;
- `native_status: APPEND-PROTOTYPE`;
- `ga_status: NO-GO`;
- `r3b_complete: false`;
- `no_native_binary: true`;
- `public_native.public_runtime_mode: "vm"`.

Other builtins, collection index operations, nested host calls, host-call
composition, and non-list receivers remain outside this prototype. The public
native path still falls back to the VM for append programs.

## R3b-11: private append/index composition prototype

R3b-11 adds `pealang/_r3b_compose_prototype.py`, a private module that lowers
module-level programs which `append` to a list and then read or write list
indexes through `GET_INDEX` and `SET_INDEX` into
`pea-native-compose-prototype-v1`. It is not in the public API snapshot or any
analysis namespace. This phase produces no native binary. It composes R3b-10's
append host call with R3b-2's collection indexes and admits only scalar/list
constants, a statically known list receiver, exactly two append arguments, and
integer list indexes.

Run the check:

```bash
python scripts/verify_native_compose_prototype.py
```

It executes `examples/native/compose.pea` on both runtimes and writes
`reports/native-r3b/compose-module.json` only when output and result match. The
evidence says:

- `status: PASS` only after both real executions;
- `native_status: COMPOSE-PROTOTYPE`;
- `ga_status: NO-GO`;
- `r3b_complete: false`;
- `no_native_binary: true`;
- `public_native.public_runtime_mode: "vm"`.

Pure append, pure indexing, dicts, string indexes, nested host calls, iterators,
exceptions, handlers, scopes, imports, async, branches, binary operations, user
functions, and callable aliasing remain outside this prototype. The public
native path still falls back to the VM for composition programs.

## R3b-12: private finally/handler-cleanup prototype

R3b-12 adds `pealang/_r3b_finally_prototype.py`, a private module that lowers
module-level `PUSH_HANDLER`/`POP_HANDLER`/`RAISE` control flow that includes a
`finally` target into `pea-native-finally-prototype-v1`. It is not in the public
API snapshot or any analysis namespace. This phase produces no native binary. It
supports try/finally and try/catch/finally with untyped, optionally bound catch
names and string-constant throws, matching current VM handler behavior.

Run the check:

```bash
python scripts/verify_native_finally_prototype.py
```

It executes `examples/native/finally.pea` on both runtimes and writes
`reports/native-r3b/finally-cleanup.json` only when output and result match. The
evidence says:

- `status: PASS` only after both real executions;
- `native_status: FINALLY-PROTOTYPE`;
- `ga_status: NO-GO`;
- `r3b_complete: false`;
- `no_native_binary: true`;
- `public_native.public_runtime_mode: "vm"`.

Typed dispatch, structured error field reads, nested handlers, rethrow,
exceptional scope unwinding, and finally execution for uncaught throws through
finally-only handlers remain outside this prototype (the prototype matches the
current VM's behavior for the uncaught finally-only case). The public native backend now supports finally programs via R3b native dispatch.

## R3b-13: private rethrow/caught-error prototype

R3b-13 adds `pealang/_r3b_rethrow_prototype.py`, a private module that extends
the R3b-6 structured-error/catch shape to allow rethrowing the caught bound
name inside a catch body (`LOAD e; RAISE`) into
`pea-native-rethrow-prototype-v1`. It is not in the public API snapshot or any
analysis namespace. This phase produces no native binary. It checks real VM
parity for output, result, and uncaught-rethrow behavior.

Run the check:

```bash
python scripts/verify_native_rethrow_prototype.py
```

It executes `examples/native/rethrow.pea` on both runtimes and writes
`reports/native-r3b/rethrow-caught.json` only when output and result match. The
evidence says:

- `status: PASS` only after both real executions;
- `native_status: RETHROW-PROTOTYPE`;
- `ga_status: NO-GO`;
- `r3b_complete: false`;
- `no_native_binary: true`;
- `public_native.public_runtime_mode: "vm"`.

Nested handlers, typed catch changes, finally, and exceptional scope unwinding
remain outside this prototype. The public native backend now supports rethrow programs via R3b native dispatch.

## R3b-14: private nested-handler prototype

R3b-14 adds `pealang/_r3b_nested_handler_prototype.py`, a private module that
lowers module-level nested `PUSH_HANDLER`/`POP_HANDLER`/`RAISE` control flow for
simple string throws with untyped, optionally bound catch names into
`pea-native-nested-handler-prototype-v1`. It checks real VM parity for output,
result, and handler cleanup. It produces no native binary.

Run the check:

```bash
python scripts/verify_native_nested_handler_prototype.py
```

Evidence says `status: PASS` only after real parity, `native_status:
NESTED-HANDLER-PROTOTYPE`, `ga_status: NO-GO`, `r3b_complete: false`,
`no_native_binary: true`, and `public_runtime_mode: "native"`. Finally-with-nesting interactions outside scope and broader typed-catch/finally
combinations remain outside this native-lowering module.

## R3b-15: private exceptional scope-unwind prototype

R3b-15 adds `pealang/_r3b_scope_unwind_prototype.py` for module-level `using`
scopes unwound through simple string throws caught by typed or untyped handlers (with simple catch-body field reads), into
`pea-native-scope-unwind-prototype-v1`. It checks real VM parity for output,
result, scope state, and dispose log. No native binary.

Run: `python scripts/verify_native_scope_unwind_prototype.py`. Evidence reports
`SCOPE-UNWIND-PROTOTYPE`, `NO-GO`, `r3b_complete: false`.

## R3b-16: private typed nested-handler prototype

R3b-16 adds `pealang/_r3b_typed_nested_prototype.py` for nested handlers with
typed/untyped catches and structured error field reads, into
`pea-native-typed-nested-prototype-v1`. It checks real VM parity. No native
binary. R3b is not complete.

Run: `python scripts/verify_native_typed_nested_prototype.py`.

## CI

`.github/workflows/native-r3b.yml` runs by `workflow_dispatch` on Ubuntu,
Windows, and macOS with `ziglang==0.13.0`, builds both the subset binary and the
collection native-lowering binary, verifies the private call, iterator,
throw, structured-error, resource-scope, scalar-binding, import/module, append,
append/index composition, finally/handler-cleanup, rethrow/caught-error, and nested-handler
prototypes, runs the tests, and uploads the binaries and evidence. It does not
publish or sign anything.

## What remains before R3b is complete

- full public bytecode coverage: imports, async, and stdlib bindings.
  Collection/index operations are privately prototyped in R3b-2,
  calls/closures in R3b-3, iterators/for-loops in R3b-4, plain string
  throw/catch in R3b-5, structured errors with typed catch binding in R3b-6,
  and normal-exit resource scopes in R3b-7, scalar builtins in R3b-8,
  in-memory import/module loading in R3b-9, append in R3b-10,
  append/index composition in R3b-11, finally/handler-cleanup in R3b-12, and
  rethrow/caught-error in R3b-13, nested handlers in R3b-14, and exceptional scope unwind in R3b-15. Supported R3b shapes are now dispatched by the
  public native backend (Python-native execution, no C binary); unsupported shapes
  still fall back to the VM. Broader typed-catch/finally nesting combinations and external module-map
  imports remain outside the public native dispatch;
- a native front end or PEAC loader so source does not need CPython to compile;
- CLI parity for `pea run`, `pea build`, and diagnostics in the native binary;
- cross-OS differential tests against the Python runtime;
- independent binary/dependency inspection, SBOM/provenance, and named approval.

Until those exist, the R3a PyInstaller launcher remains a packaged launcher that
still contains Python. GA remains `NO-GO`.
