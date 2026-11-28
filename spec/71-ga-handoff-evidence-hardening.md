# GA handoff and CI evidence hardening

Phase 128 at version 5.28.0 is a Wave 11 maintenance release.
It is additive in metadata, documentation, and verification hardening only, and
it does not change the frozen 3.0 language surface, the public API snapshot, or
the stable feature registry.

Phase 128 hardens GA handoff evidence without creating evidence.
Strict evidence-pack gates now fail on zero discovery, historical library-only
gates exit NO-GO when invoked as modules, the performance gate compares against
a pinned baseline job, Node installs are lockfile-backed, browser checks retain
a report, and scanner installs are pinned. The handoff remains NO-GO until
genuine evidence and named approvals are retained.

The release keeps `SECTIONS` at 13, preserves every pinned component version,
and leaves the core freeze digest unchanged.
