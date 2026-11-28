# Fail-closed gate output normalization

Phase 132 at version 5.32.0 is a Wave 12 maintenance release.
It is additive in metadata, documentation, and verification hardening only, and
it does not change the frozen 3.0 language surface, the public API snapshot, or
the stable feature registry.

Phase 132 normalizes the fail-closed JSON contract shared by the nine
historical gate module invocations. Each direct invocation now reports version,
target, decision NO-GO, gate FAIL, a non-empty reason, and an empty approvals
list while exiting nonzero. No approvals are implied and no evidence is created;
deterministic CLI validators remain the only standalone evidence interfaces.
The performance baseline advances to the latest tagged release and the frozen
3.0 core is unchanged.

The release keeps `SECTIONS` at 13, preserves every pinned component version,
and leaves the core freeze digest unchanged.
