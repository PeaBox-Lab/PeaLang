# Capability gate invocation hardening

Phase 131 at version 5.31.0 is a Wave 12 maintenance release.
It is additive in metadata, documentation, and verification hardening only, and
it does not change the frozen 3.0 language surface, the public API snapshot, or
the stable feature registry.

Phase 131 hardens historical capability gate invocation without
creating evidence. The seven Wave 8 capability modules now exit NO-GO/FAIL when
invoked directly, matching the two historical library-only gates. Deterministic
CLI validators remain the only standalone interfaces, strict zero discovery
still fails closed, and the handoff remains NO-GO until genuine evidence and
named approvals are retained. The performance baseline advances to the latest
tagged release while the frozen 3.0 core is unchanged.

The release keeps `SECTIONS` at 13, preserves every pinned component version,
and leaves the core freeze digest unchanged.
