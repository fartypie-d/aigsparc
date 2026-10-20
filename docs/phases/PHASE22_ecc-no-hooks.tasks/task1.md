---
task: 1
status: done
commits: [cfa63e4, 81fc2fc]
cost: unknown
---

## Task 1: RED — ECC step contract tests
- **Agent**: you directly (`tests/` never delegated — PITFALLS 14).
- **Target**: new `tests/test_install_ecc_step.py` (+ `tests/_install_helpers.py` only if a shared helper is needed).
- **Seam to freeze**: `INSTALL_SELFTEST_ECC=1` runs only step 3/7 against a fake ECC checkout and exits (pick the
  exact shape — whether it skips `sync_ecc_checkout` or uses a local bare origin — and document it in HANDOFF).
  The fake `install.sh` in the fake checkout appends its argv (one line per call) to a log file and, when an env
  knob is set, prints a plan line containing `settings.json` or exits non-zero on `--dry-run`.
- **Cases**:
  1. Clean plan → two calls in order: `--dry-run <langs> --no-hooks`, then `<langs> --no-hooks`; exit 0.
  2. Dry-run output mentions `settings.json` → only the dry-run call happens; stderr names `settings.json`; install.sh continues (exit 0 for the seam).
  3. Dry-run exits non-zero → no real install call; stderr warns.
  4. No languages → no calls at all (existing skip message unchanged).
- **Done when**: every new test fails on the current `install.sh` for the right reason (seam missing / wrong argv), FAIL lines pasted into HANDOFF; commit the tests alone.
