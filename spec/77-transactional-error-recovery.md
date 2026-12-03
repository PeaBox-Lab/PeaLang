# Transactional error recovery and append/index composition

Phase 134 at version 5.35.1 continues the R3b error-handling arc. It is
additive in private prototype code, documentation, and verification coverage
only. It does not change the frozen 3.0 language surface, the public API
snapshot, `SECTIONS`, the fixed release metrics, or the stable feature
registry.

## Transactional rollback

`pealang/error_recovery.py` adds a private `StateTransaction` undo log and a
`transactional` context manager. Callers explicitly snapshot a mapping entry,
list item, or attribute before a speculative mutation. `commit()` accepts the
mutation and drops the undo log; `rollback()` restores every recorded value in
reverse order and is idempotent. The primitive is exception-agnostic, so the
same path covers explicit failure, cancellation, timeouts, and a lost
speculative race.

The module is public: `StateTransaction` and `transactional` are exported from
`pealang.error_recovery` and `pealang` for production use. Underscore-prefixed
aliases remain for backward compatibility.

## Append/index composition prototype

`pealang/_r3b_compose_prototype.py` adds the private R3b-11 prototype. It
composes R3b-10's `append(list, value)` host call with `GET_INDEX` and
`SET_INDEX` list reads and writes into `pea-native-compose-prototype-v1`. It
admits only scalar/list constants, a statically known list receiver, exactly two
append arguments, and integer list indexes. It checks real VM parity for output
and result.

The prototype produces no native binary, rejects pure append, pure indexing,
dicts, string indexes, nested host calls, and callable aliasing, and leaves the
public native path on the Python VM. R3b is not complete.

## Invariants

- `SECTIONS == 13` and `SPEC_VERSION == 5.35.1`.
- Core freeze digest `2e9f93e8506331d00131a33c3b99d799c3893d5f3ea1680acd3d2458327d461d`.
- `PUBLIC_API_SNAPSHOT.json` remains a compatible baseline with 92 added symbols.
- Release metrics remain `436` / `500` / `250` / `0` / `PASS`.
- GA remains `NO-GO`; no synthetic PASS record or approval is created.
