# Finally/handler-cleanup prototype

Phase 135 at version 5.36.0 continues the R3b error-handling arc. It is
additive in private prototype code, documentation, and verification coverage
only. It does not change the frozen 3.0 language surface, the public API
snapshot, `SECTIONS`, the fixed release metrics, or the stable feature
registry.

## R3b-12 finally/handler-cleanup

`pealang/_r3b_finally_prototype.py` adds the private R3b-12 prototype. It
lowers module-level `PUSH_HANDLER`/`POP_HANDLER`/`RAISE` control flow that
includes a `finally` target into `pea-native-finally-prototype-v1`. It supports
try/finally and try/catch/finally with untyped, optionally bound catch names
and string-constant throws, and checks real VM parity for output and result.

The prototype produces no native binary. It matches current VM behavior where
finally-only handlers do not run on an uncaught throw. Typed dispatch,
structured error field reads, nested handlers, rethrow, and exceptional scope
unwinding remain outside this prototype. The public native path remains on the
Python VM. R3b is not complete.

## Invariants

- `SECTIONS == 13` and `SPEC_VERSION == 5.36.0`.
- Core freeze digest `2e9f93e8506331d00131a33c3b99d799c3893d5f3ea1680acd3d2458327d461d`.
- `PUBLIC_API_SNAPSHOT.json` remains a compatible baseline with 92 added symbols.
- Release metrics remain `436` / `500` / `250` / `0` / `PASS`.
- GA remains `NO-GO`; no synthetic PASS record or approval is created.
