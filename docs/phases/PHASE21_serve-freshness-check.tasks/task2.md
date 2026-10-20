---
task: 2
status: done
commits: [17d139f]
cost: unknown
---

## Task 2: RED — freeze `freshness` / `recycle` behaviour in tests
- **Agent**: you (orchestrator) directly — `tests/` is never delegated (PITFALLS 14).
- **Target file**: `tests/test_serve_ctl.py` (keep the `unittest.main()` guard last — PITFALLS 35).
- **Prerequisite**: task1 done (serve-ctl is now the host version).
- **Goal**: every new test FAILS on the task1 script — paste the real FAIL lines into HANDOFF (PITFALLS 42).
  No mutation testing in this RED task.

### Test seams (env overrides — a contract with task3)
- `OPENCODE_SERVE_PROC_ROOT` (default `/proc`): fake proc tree — `<root>/<pid>/` dir whose mtime = start epoch,
  `<root>/<pid>/exe` symlink (target ending in ` (deleted)` for the skew case).
- `OPENCODE_SERVE_CONFIG_DIR` (default `$HOME/.config/opencode`), `OPENCODE_SERVE_CONFIG_FILES`
  (default `opencode.json model-policy.json provider-models.json`).
- `OPENCODE_SERVE_START_EPOCH`: start time known by other means (no-proc platforms); without it and without a proc
  entry the fallback is `ps -o lstart= -p <pid>`.
- Existing `OPENCODE_SERVE_STATE_DIR` for the pidfile and delegation lock files. Use a real dummy process
  (`subprocess.Popen(["sleep","300"])`, killed in `tearDown`) so `kill -0` is true.

### Cases (exit code + stable first word on stdout)
1. No pidfile / dead pid → `freshness` prints `NOT_RUNNING`, exit 0.
2. Start epoch newer than all config files, exe not deleted → `FRESH`, exit 0.
3. Exe link ends in ` (deleted)` → `STALE`, exit 1, reason mentions the binary.
4. A config file mtime > start epoch → `STALE`, exit 1, reason names the file.
5. Start time undeterminable (no proc entry, no `OPENCODE_SERVE_START_EPOCH`, `ps` forced to fail via a PATH shim)
   → `UNKNOWN`, exit 3. **Never `FRESH`** — the queue row's "no silent skip" contract.
6. `recycle` when FRESH → `FRESH`, exit 0, process alive.
7. `recycle` when STALE, nothing in flight → `RECYCLED`, exit 0, process gone, pidfile removed.
8. `recycle` when STALE and a delegation lock is held (hold `flock` on
   `$OPENCODE_SERVE_STATE_DIR/opencode-<x>-<hash>.lock`; read `core/scripts/run-delegation.sh` ~lines 159–200 for
   the real name and the macOS mkdir-lock shape, freeze both) → `STALE_BUSY`, exit 1, process alive.
9. `recycle` when in-flight state cannot be determined (lock dir unreadable) → refuse, exit 3, process alive.
10. `usage` lists `freshness` and `recycle`; unknown action still exits 64.

### Done when
- `python3 -m unittest tests.test_serve_ctl -v`: earlier tests pass, every new one fails for the right reason
  (not import/syntax). `Ran N` + FAIL list in HANDOFF.
- Commit tests alone (PITFALLS 27).
