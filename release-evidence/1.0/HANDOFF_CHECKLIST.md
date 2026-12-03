# GA evidence handoff checklist

Current release: 5.35.1.

Status: **NO-GO until populated with genuine verified evidence**.

- [ ] Real CI matrix and pytest reports retained.
- [ ] Public-index clean-machine install plus `pea doctor` retained (isolated
      clean-venv evidence is necessary but not sufficient).
- [ ] Strict validator runs with empty discovery return FAIL, not PASS
      (`scripts/check_operational_evidence.py --strict`).
- [ ] Real offline, upgrade, and rollback install records retained
      (`scripts/verify_install_scenarios.py`).
- [ ] Scanner reports retained.
- [ ] Signed wheel, sdist, container, SBOM, provenance, and reproducibility
      records retained.
- [ ] Manual third-party license review retained.
- [ ] Live database, cloud store, SharePoint, SFTP, and Redis evidence retained.
- [ ] Independent security review, threat model, and remediation log retained.
- [ ] Multi-hour soak/load report retained.
- [ ] Support, incident, and rollback drill records retained.
- [ ] Release, security, and operations owner approvals retained.
- [ ] Collector index, capability reports, and `GA_DECISION.json` retained from
      a strict run (`scripts/check_operational_evidence.py --strict`).

Do not create synthetic PASS records. Existing deterministic gates remain the
validators; this checklist only tracks real handoff material. The assembly
pipeline is documented in `docs/OPERATIONAL_EVIDENCE.md`.
