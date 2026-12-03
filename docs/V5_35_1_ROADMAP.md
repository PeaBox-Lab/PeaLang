# PeaLang v5.35.1 roadmap — transactional error recovery and R3b-11 composition

Status: planned for the local-only next-version build
Parent: v5.33.0
Target: v5.35.1 (minor increment)
Constraint: frozen release surfaces and public API snapshot remain unchanged.

## Goal

Finish the R3b error-handling arc and the R3b-10 follow-up composition by:

1. structured errors (R3b-6)
2. throw propagation (R3b-7)
3. cancellation scopes (R3b-8)
4. scalar bindings (R3b-8)
5. private import/module prototype (R3b-9)
6. private append host-call prototype (R3b-10)
7. **private append/index composition prototype (R3b-11)**
8. **transactional error recovery and rollback (5.34.0 prototype; retained here)**

## Scope

### In scope — private prototypes

- `_StateTransaction` undo log with explicit snapshot/commit/rollback, plus the
  `_transactional` context manager. Covered by
  `tests/test_error_recovery_v534.py`.
- R3b-11: append + `GET_INDEX`/`SET_INDEX` composition covered by
  `tests/test_native_compose_prototype_r3b.py` and
  `scripts/verify_native_compose_prototype.py`.

### Out of scope

- Changing the frozen core digest or `CORE_SURFACES`.
- Adding symbols to the official public API snapshot.
- Changing release metrics (`436`/`500`/`250`/`0`/`PASS`).
- Enabling general GA readiness. GA remains `NO-GO`.
- Publishing, tagging, or pushing.
- Changing existing workflow triggers (no daily/scheduled jobs).

## Verification

- `python -m pytest tests/test_error_recovery_v534.py tests/test_native_compose_prototype_r3b.py -q`
- Full suite: `python -m pytest -q`
- Release gates unchanged: `core_freeze`, public API snapshot, metrics.

## Commit sequence (local only)

1. `R3b-11: add private append/index composition prototype`
2. `v5.35.1: add transactional state rollback prototype`
3. `v5.35.1: bump version and update release metadata`
4. `v5.35.1: local build verification`
