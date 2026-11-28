# Version residual hygiene and baseline refresh

Phase 130 at version 5.30.0 is a Wave 12 maintenance release.
It is additive in metadata, documentation, and verification hardening only, and
it does not change the frozen 3.0 language surface, the public API snapshot, or
the stable feature registry.

Phase 130 detects stale current-version residuals across the active
release surface. Runtime metadata, specification metadata, packaging manifests,
SDK packages, lockfiles, container labels, examples, and current documentation
must report the active release only. Historical notes and the manifest's
previous-version field remain the sole places where the prior tag is expected.
The performance baseline advances to the latest tagged release while the GA
evidence boundary stays NO-GO and the frozen 3.0 core is unchanged.

The release keeps `SECTIONS` at 13, preserves every pinned component version,
and leaves the core freeze digest unchanged.
