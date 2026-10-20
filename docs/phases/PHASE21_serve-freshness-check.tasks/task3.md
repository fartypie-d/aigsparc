---
task: 3
status: done
commits: [0d7f0e3, 2d644d9, e9da2b3]
cost: unknown
---

## Task 3: GREEN — implement `freshness` and `recycle`
- **Agent**: `kit-scripts` implementer via the **same frozen copy** made in task1 (not the live symlinks).
- **Target**: `core/scripts/opencode-serve-ctl.sh` only.
- **Prerequisite**: task2 committed.
- **Reference (inline it in the delegation prompt — staged at `.orchestrate/assets/host/model-doctor-cron.check_serve_freshness.sh`,
  grade = measured 2026-10-19, host `~/.local/bin/model-doctor-cron.sh` lines 30–98)**. Required differences:
  - find the serve via `$PID_FILE` + `kill -0`, not `pgrep -x opencode`;
  - unknown start time → `UNKNOWN` exit 3 (the host returns 0 silently — the bug the queue row names);
  - start time: `$OPENCODE_SERVE_PROC_ROOT/<pid>` mtime → else `$OPENCODE_SERVE_START_EPOCH` → else
    `ps -o lstart= -p <pid>` parsed by `date -d` (GNU) or `date -j -f '%a %b %d %T %Y'` (BSD); any failure → UNKNOWN;
  - binary skew: exe ` (deleted)` when a proc tree exists; without one, compare the mtime of the resolved
    `opencode` binary (`command -v opencode`) with the start time — newer binary = STALE;
  - `recycle` in-flight guard = delegation locks under `$STATE_DIR` (non-blocking flock probe on Linux, lock-dir
    presence for the mkdir variant), **not** `GET /session/status` — that endpoint is per-directory on this serve
    (measured 2026-10-19: OpenAPI params `directory`,`workspace`; returned `{}` idle). Undeterminable → exit 3;
  - `recycle` reuses the existing `stop` path (no duplicated kill loop); the next delegation's `ensure` lazy-starts;
  - bash 3.2 compatible (no `mapfile`, `${var,,}`, associative arrays); argument count stays 1.
- **Do not**: change existing subcommands' behaviour; touch the real serve.

### Done when
- task2 tests green; full suite green; `bash -n` clean.
- Mutations in `.orchestrate/mutation/`: (a) UNKNOWN returns 0, (b) lock probe removed — each turns a test red.
- Reviewer pass; implementation committed separately from tests.
