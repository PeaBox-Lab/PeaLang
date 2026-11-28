# Release packaging and SDK metadata alignment

Phase 127 at version 5.27.0 is a Wave 11 maintenance release.
It is additive in metadata, documentation, and verification hardening only, and
it does not change the frozen 3.0 language surface, the public API snapshot, or
the stable feature registry.

Phase 127 aligns the current release surface with its packaging and
SDK metadata. The Python package, runtime, specification, container label,
release manifest, tracked SDK manifests, generated SDK manifests, and lockfiles
report the same version. Stale current-release prose is labelled historical;
frozen component pins and the 3.0 core are unchanged.

The release keeps `SECTIONS` at 13, preserves every pinned component version,
and leaves the core freeze digest unchanged.
