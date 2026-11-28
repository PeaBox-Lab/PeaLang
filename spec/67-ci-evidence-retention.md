# CI evidence retention and performance gate repair

Phase 124 at version 5.24.0 is a Wave 10 maintenance release.
It repairs evidence retention, SDK contracts, and verification metadata without
changing the frozen 3.0 language surface, the public API snapshot, or the
stable feature registry.

Phase 124 introduced CI evidence retention without creating evidence.
Phase 128 replaces the self-generated performance baseline with a pinned
`v5.27.0` baseline job; the compare job only downloads that baseline,
invokes the real `pea benchmark` CLI path, writes `perf_report.json`, and
applies the existing regression threshold. Node installs use `npm ci`, the
browser check uploads `browser-report.txt`, and scanner installs are pinned.
Python, Java, and Node matrices retain their reports; security workflows
retain Bandit, pip-audit, Semgrep, Trivy, and secret-scan reports. The GA
handoff remains NO-GO until genuine evidence is populated.

The release keeps `SECTIONS` at 13, preserves every pinned component version,
and leaves the core freeze digest unchanged.
