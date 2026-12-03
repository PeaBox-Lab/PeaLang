# One-language roadmap

Goal: make PeaLang the one runtime for workflows, services, data, UI, and
systems work — simple enough that one install command and one run command cover
every workload that previously needed Python, Java, Rust, TypeScript, or Go.

This is a multi-year program, not a `5.x` maintenance phase. R1-R3a change only
distribution and tooling. R3b onward requires an explicit decision to unfreeze
the 3.0 core; that decision is requested before any language-surface change.

## Ground rules

- One install: `pip install pealang` today, a single `pea` binary after R3.
- One run: `pea run <file|project>` for every workload.
- One toolchain: `pea new`, `pea build`, `pea test`, `pea run`,
  `pea package`, `pea publish`.
- Compatibility first: existing Python/Java/TypeScript/Rust code runs through
  bridges before anyone has to rewrite it.
- Every phase ends with a copy-paste command that proves the phase works.
- No synthetic PASS records. The GA decision stays `NO-GO` until real retained
  evidence and named approvals exist.

## Phases

### R1 - One-command install and run (started here)

Fix the obstacles that stop a new user from running PeaLang in one command:
working `pea --help`, a correct wheel path in the container build, current
install documentation, and a regression check that runs a real program.

Check: `python -m pealang.cli --help` and
`python -m pealang.cli run examples/getting_started/hello.pea`.

### R2 - Published, signed distribution (pipeline prepared; not published)

Build a byte-identical wheel and sdist bundle with checksums, CycloneDX SBOM,
source provenance, and optional Ed25519 signing. A guarded workflow publishes
only after real secrets, a matching tag, a `release` environment approval, and
signature verification are present. No registry artifacts or GA approval are
claimed by this phase.

Check: `python scripts/build_release_bundle.py --outdir dist/release-r2` then
`python scripts/verify_release_bundle.py dist/release-r2`. See
`docs/RELEASE_BUNDLE.md`.

**R2b - One-command local start (done here):** `start.bat` for Windows and
`start.sh` for Linux/macOS create `.venv`, install the tracked wheel (or fall
back to source), and forward arguments to `pea`.
No new CLI command or language surface is added.

Check: `start.bat run examples\getting_started\hello.pea` on Windows or
`./start.sh run examples/getting_started/hello.pea` elsewhere. See
`docs/LOCAL_START.md`.

**R2c - Isolated clean-install evidence (done here):** refresh the tracked
wheel so it matches current source, then install it in a fresh virtual
environment and retain real command output from the module CLI, console script,
`pea doctor`, and a runnable example. CI repeats this across OS/Python versions.
This is isolated-environment evidence, not a public-index or clean-machine
claim.

Check: `python scripts/verify_clean_install.py`. See
`docs/CLEAN_INSTALL_EVIDENCE.md`.

**R2d - First-contact help UX (done here):** review of the reported first-run
transcript found that `help` and `?` were silently treated as language
expressions in the REPL while the banner only mentioned `:help`. The REPL now
accepts `help`, `?`, and `help <topic>`, echoes expression results, and explains
shell commands in its help text. A `pe` console alias is added for the short
form users tried. This changes presentation only, not language or public API.

Check: pipe `help`, `?`, `help variables`, `print 1 + 2`, and `exit` into `pea`,
then run `pe --help`. See `docs/REPL_GUIDE.md`.

**R2e - Operational evidence assembly (done here):** add a fail-closed pipeline
that maps retained CI, scanner, install, and release-bundle artifacts into the
seven pinned capability gates, hashes every source, runs offline/upgrade/rollback
install scenarios, and records an honest `GA_DECISION.json`. It never creates a
PASS record or approval. See `docs/OPERATIONAL_EVIDENCE.md`.

Check: `python scripts/collect_operational_evidence.py --spec release-evidence/1.0/EVIDENCE_SPEC.template.json --outdir release-evidence/1.0/collected --allow-missing`, then
`python scripts/check_operational_evidence.py --outdir release-evidence/1.0/collected --index release-evidence/1.0/collected/EVIDENCE_INDEX.json --strict`.

Remaining publication work: real PyPI/npm/Maven/container credentials, a pushed
release tag, retained post-install evidence, and `pea doctor` output from a
clean machine. GA stays `NO-GO`.

### R3 - Standalone runtime

**R3a - Packaged launcher (done here):** bundle the current Python runtime and
the `pealang` package into one file. The target machine needs no Python
installation, but the artifact still contains Python. The frozen language core
is unchanged.

Check: `python scripts/build_standalone.py`, then
`build\standalone\pea.exe run examples/getting_started/hello.pea` on Windows or
`./build/standalone/pea run examples/getting_started/hello.pea` elsewhere.

**R3b - Native standalone runtime (core unfreeze decision required):** replace
the bundled Python runtime with a native PeaLang runtime and single-binary
compiler. This is the boundary between a packaged DSL and a language people can
adopt on its own.

Check: a single native `pea` binary runs a PeaLang program with no Python
runtime bundled or installed.

Core unfreeze decision: granted by the user on 2026-11-30. It permits R3b work
to change the 3.0 core when a phase needs to. This phase deliberately leaves the
frozen digest, public API snapshot, `SECTIONS`, and release metrics unchanged.

**R3b-1 - Native subset executable (done here):** compile the existing native IR
C emitter with pinned `ziglang==0.13.0` into a real executable, run it, compare
its output with the Python VM, and reject binaries containing Python runtime
markers. This is a subset: calls, imports, modules, and the current `hello.pea`
example still fall back to the Python VM. R3b is not complete. See
`docs/NATIVE_R3B.md`.

Check: `python -m pip install ziglang==0.13.0`, then
`python scripts/build_native_binary.py`.

**R3b-2 - Private collection/index prototype (done here):** add an
underscore-prefixed lowering prototype for `LIST`, `DICT`, `GET_INDEX`,
`GET_PROPERTY`, `SET_INDEX`, and `SET_PROPERTY`. It builds a real Python-free
binary from a private C emitter with pinned `ziglang==0.13.0`, compares output
with the Python VM, and rejects binaries with Python runtime markers. The public
native path continues to fall back to the VM for these programs; no public API,
version, or freeze surface changes. R3b is not complete. See
`docs/NATIVE_R3B.md`.

Check: `python scripts/build_native_collection_prototype.py`.

**R3b-3 - Private call/return prototype (done here):** add an
underscore-prefixed lowering prototype for `FUNCTION`, `CALL`, and `RETURN`.
It compares the standard VM and the private prototype on recursion, literal
defaults, and closure capture. It produces no native binary and does not change
the public native backend, API snapshot, versions, or frozen digest. R3b is not
complete. See `docs/NATIVE_R3B.md`.

Check: `python scripts/verify_native_call_prototype.py`.

**R3b-4 - Private iterator/for-loop prototype (done here):** add an
underscore-prefixed lowering prototype for `ITER`, `ITER_NEXT`, and
`CLOSE_ITER`. It compares the standard VM and the private prototype on list,
dict, and ASCII string sources plus `break`/`continue` cleanup. It produces no
native binary and does not change the public native backend, API snapshot,
versions, or frozen digest. R3b is not complete. See `docs/NATIVE_R3B.md`.

Check: `python scripts/verify_native_iterator_prototype.py`.

**R3b-5 - Private string-throw prototype (done here):** add an
underscore-prefixed lowering prototype for module-level string-constant
`RAISE` with untyped, unbound `PUSH_HANDLER`/`POP_HANDLER` catch control flow.
It checks real VM parity for thrown-string/catch output and handler cleanup.
It produces no native binary, does not model structured error values, typed
catch, or `finally`, and does not change the public native backend, API
snapshot, versions, or frozen digest. R3b is not complete. See
`docs/NATIVE_R3B.md`.

Check: `python scripts/verify_native_throw_prototype.py`.

**R3b-6 - Private structured-error prototype (done here):** add an
underscore-prefixed lowering prototype for module-level `error(...)` values with
typed or untyped catch binding and stable-field reads. It reuses the real
`build_error`, `error_value_from_raw`, and `matches_error` helpers and checks
real VM parity for output, result, and handler cleanup. It produces no native
binary, does not model `finally`, rethrow, nested handlers, full record output,
or non-stable error fields, and does not change the public native backend, API
snapshot, versions, or frozen digest. R3b is not complete. See
`docs/NATIVE_R3B.md`.

Check: `python scripts/verify_native_structured_error_prototype.py`.

**R3b-7 - Private resource-scope prototype (done here):** add an
underscore-prefixed lowering prototype for module-level, straight-line `using`
blocks that compile to `SCOPE_ENTER`/`SCOPE_EXIT`. It reuses the real
`ResourceScopeManager` and checks real VM parity for output, result, LIFO scope
history, and cleanup logs. It produces no native binary, does not model branches
out of scopes, exception unwinding, `finally`, calls, collections, iterators,
imports, async, or the `scopes` host namespace, and does not change the public
native backend, API snapshot, versions, or frozen digest. R3b is not complete.
See `docs/NATIVE_R3B.md`.

Check: `python scripts/verify_native_resource_scope_prototype.py`.

**R3b-8 - Private scalar-bindings prototype (done here):** add an
underscore-prefixed lowering prototype for the six scalar VM host builtins
`len`, `str`, `int`, `number`, `upper`, and `lower`. It reuses the compiled
`LOAD`/`CALL` shape and checks real VM parity for output and result with strict
type, arity, and call-shape validation. It produces no native binary, rejects
collections, strings parsed as numbers, non-ASCII text, unknown builtins,
nested host calls, aliasing, and bare callable exposure, and does not change the
public native backend, API snapshot, versions, or frozen digest. R3b is not
complete. See `docs/NATIVE_R3B.md`.

Check: `python scripts/verify_native_scalar_bindings_prototype.py`.

**R3b-9 - Private import/module prototype (done here):** add an
underscore-prefixed lowering prototype for module-level `IMPORT`, `EXPORT`, and
exported scalar property reads through an in-memory loader. It checks real VM
parity for output, result, and import cache use, performs no filesystem module
resolution, produces no native binary, and does not model nested imports,
functions, collections, iterators, exceptions, scopes, async, branches, import
manifests, or physical resolution. It does not change the public native backend,
API snapshot, versions, or frozen digest. R3b is not complete. See
`docs/NATIVE_R3B.md`.

Check: `python scripts/verify_native_import_prototype.py`.

**R3b-10 - Private append host-call prototype (done here):** add an
underscore-prefixed lowering prototype for module-level `append(list, value)`
calls into `pea-native-append-prototype-v1`. It mirrors the VM's `append`
builtin, admits only list receivers with exactly two arguments, checks real VM
parity for output and result, produces no native binary, and does not change the
public native backend, API snapshot, versions, or frozen digest. R3b is not
complete. See `docs/NATIVE_R3B.md`.

Check: `python scripts/verify_native_append_prototype.py`.

**R3b-11 - Private append/index composition prototype (done here):** add an
underscore-prefixed lowering prototype that composes R3b-10's `append(list,
value)` call with `GET_INDEX` and `SET_INDEX` list reads and writes into
`pea-native-compose-prototype-v1`. It admits only scalar/list constants, a
statically known list receiver, exactly two append arguments, and integer list
indexes, and checks real VM parity for output and result across append, read,
and write. It produces no native binary, rejects pure append, pure indexing,
dicts, string indexes, nested host calls, and callable aliasing, and does not
change the public native backend, API snapshot, versions, or frozen digest. R3b
is not complete. See `docs/NATIVE_R3B.md`.

Check: `python scripts/verify_native_compose_prototype.py`.

**R3b-12 - Private finally/handler-cleanup prototype (done here):** add an
underscore-prefixed lowering prototype for module-level `PUSH_HANDLER`/
`POP_HANDLER`/`RAISE` control flow that includes a `finally` target, into
`pea-native-finally-prototype-v1`. It supports try/finally and
try/catch/finally with untyped, optionally bound catch names and string-constant
throws, and checks real VM parity for output and result. It produces no native
binary, matches current VM behavior where finally-only handlers do not run on an
uncaught throw, and does not model typed dispatch, structured error field reads,
nested handlers, rethrow, or exceptional scope unwinding. It does not change the
public native backend, API snapshot, versions, or frozen digest. R3b is not
complete. See `docs/NATIVE_R3B.md`.

Check: `python scripts/verify_native_finally_prototype.py`.

**R3b-13 - Private rethrow/caught-error prototype (done here):** add an
underscore-prefixed lowering prototype that extends the structured-error/catch
shape to allow rethrowing the caught bound name inside a catch body
(`LOAD e; RAISE`) into `pea-native-rethrow-prototype-v1`. It checks real VM
parity for output, result, and uncaught-rethrow behavior. It produces no native
binary, does not model nested handlers, typed catch changes, finally, or
exceptional scope unwinding, and does not change the public native backend, API
snapshot, versions, or frozen digest. R3b is not complete. See
`docs/NATIVE_R3B.md`.

Check: `python scripts/verify_native_rethrow_prototype.py`.

**R3b-14 - Private nested-handler prototype (done here):** add an
underscore-prefixed lowering prototype for module-level nested
`PUSH_HANDLER`/`POP_HANDLER`/`RAISE` control flow for simple string throws with
untyped, optionally bound catch names into `pea-native-nested-handler-prototype-v1`.
It checks real VM parity for output, result, and handler cleanup. It produces no
native binary, does not model typed catch changes, finally-with-nesting
interactions outside scope, or exceptional scope unwinding. R3b is not complete.
See `docs/NATIVE_R3B.md`.

Check: `python scripts/verify_native_nested_handler_prototype.py`.

**R3b-15 - Private exceptional scope-unwind prototype (done here):** add an
underscore-prefixed lowering prototype for module-level `using` scopes unwound
through simple string throws caught by typed or untyped handlers (including simple field reads) into
`pea-native-scope-unwind-prototype-v1`. It checks real VM parity for output,
result, scope state, and dispose log. No native binary. R3b is not complete.

Check: `python scripts/verify_native_scope_unwind_prototype.py`.

**R3b-16 - Private typed nested-handler prototype (done here):** add an
underscore-prefixed lowering prototype for nested handlers with typed/untyped
catches and structured error field reads into
`pea-native-typed-nested-prototype-v1`. It checks real VM parity. No native
binary. R3b is not complete.

Check: `python scripts/verify_native_typed_nested_prototype.py`.

### R4 - Python bridge

Import CPython modules and expose a C-API compatibility shim so existing Python
libraries and frameworks work before migration.

Check: a PeaLang program imports and uses `numpy` and `fastapi` through `pea run`.

### R5 - JVM bridge

Load jars, provide class/object/inheritance semantics in PeaLang, and support
JVM service integration.

Check: a PeaLang service invokes a real jar through `pea run`.

### R6 - JavaScript/TypeScript bridge

Run npm modules, provide a real JS engine boundary, and finish browser/WASM
execution so the same source runs on server and browser.

Check: a PeaLang app uses an npm package through `pea run`.

### R7 - Rust/C bridge

Consume Rust crates through a stable C ABI, add ownership/linear types and a
no-GC profile for systems work.

Check: `pea build` produces a static binary that calls a Rust crate.

### R8 - Language parity

Add classes/objects, enforce static types at compile time, make `await` work in
the interpreter, complete bytecode parity, and define a memory model.

Check: a conformance suite of 500 distinct semantic cases passes.

### R9 - Unified toolchain

Make `pea new`, `pea build`, `pea test`, `pea run`, `pea package`, and
`pea publish` real end-to-end tools instead of plan/report generators.

Check: `pea new app && cd app && pea test && pea run`.

### R10 - Framework compatibility

Provide Spring-style dependency injection, a React component model, a
FastAPI-style server, and game/embedded profiles so sector applications can be
ported without rewriting their architecture.

Check: one reference app per sector runs through `pea run`.

### R11 - Migration tooling

Automatically translate Python, Java, and TypeScript sources to PeaLang with
reviewable diffs and compatibility reports.

Check: `pea migrate ./legacy --target pea` produces a reviewable diff.

### R12 - Performance and GA

Real JIT/native code generation, GC, published benchmarks, retained evidence,
and named approvals.

Check: the evidence handoff flips from `NO-GO` to `GO` only with genuine
evidence.

## Sequencing

R1-R3a can proceed under the current freeze. R3b is the explicit unfreeze gate.
R4-R7 are parallel bridge programs after R3b. R8-R12 follow and converge on one
runnable, adoptable language.

## Definition of done

A new user downloads one artifact, writes one PeaLang file, and runs workloads
that previously required Python, Java, TypeScript, or Rust — with none of
those languages installed. R3a already satisfies the no-install part by
bundling Python; R3b removes the bundled runtime.
