# Clean-install evidence

R2c verifies that the tracked wheel actually installs and works in a fresh
virtual environment. The harness records real commands and outputs; it never
writes a synthetic PASS record.

## Run locally

```sh
python scripts/verify_clean_install.py
```

Windows evidence is written to
`release-evidence/1.0/install/CLEAN_INSTALL_<version>_WINDOWS.json`; Linux and
macOS use the matching platform name. Use `--output path/to/evidence.json` to
choose another location.

The script:

1. creates a fresh virtual environment;
2. installs `dist/pealang-<version>-py3-none-any.whl`;
3. runs `python -m pealang.cli --help`;
4. runs the installed `pea` console script and the `pe` short alias with
   `--help`;
5. parses `pea doctor` and requires the correct version plus the required
   `cryptography` dependency;
6. runs `examples/getting_started/hello.pea` and checks the real output.

Every command, return code, and output excerpt is retained in the evidence
file. `ga_status` is always `NO-GO`: install evidence alone does not open GA.

## CI matrix

`.github/workflows/clean-install.yml` repeats the check on Ubuntu, Windows, and
macOS with Python 3.10 and 3.12, and uploads each evidence file as a workflow
artifact.

## Scope

This proves an isolated virtual-environment install of the tracked wheel on
the machine that ran the harness. It does **not** prove installation from a
public index, a physically clean machine, registry publication, or GA
readiness. Those remain forward evidence tasks in
`release-evidence/1.0/HANDOFF_CHECKLIST.md`.
